"""Delil zinciri: edinim, SHA-256, salt okunur arşiv ve zincirlenmiş işlem günlüğü.

ISO/IEC 27037 ilkeleri: ham delil değiştirilmez, her işlem kayda geçer,
analiz yalnızca kopyalar üzerinde yapılır. İşlem günlüğü (custody.jsonl) her satırda
bir önceki satırın özetini taşır; günlükte sonradan yapılan değişiklik verify() ile görülür.
"""
import csv, datetime as dt, hashlib, json, os, shutil, stat

GENESIS = "0" * 64


def sha256_file(path, bufsize=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(bufsize), b""):
            h.update(chunk)
    return h.hexdigest()


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class Custody:
    """Zincirlenmiş (hash-chained) işlem günlüğü."""

    def __init__(self, path, examiner="Sibel Yeter"):
        self.path, self.examiner = path, examiner
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)

    def _last_hash(self):
        if not os.path.exists(self.path):
            return GENESIS
        last = GENESIS
        with open(self.path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)["entry_hash"]
        return last

    def log(self, action, **details):
        entry = {"time_utc": _now(), "examiner": self.examiner, "action": action,
                 "details": details, "prev_hash": self._last_hash()}
        body = json.dumps(entry, sort_keys=True, ensure_ascii=False)
        entry["entry_hash"] = hashlib.sha256(body.encode()).hexdigest()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def verify(self):
        prev = GENESIS
        with open(self.path, encoding="utf-8") as f:
            for i, line in enumerate(f, 1):
                e = json.loads(line)
                h = e.pop("entry_hash")
                if e["prev_hash"] != prev:
                    return False, f"satır {i}: zincir kopuk"
                if hashlib.sha256(json.dumps(e, sort_keys=True, ensure_ascii=False).encode()).hexdigest() != h:
                    return False, f"satır {i}: içerik değişmiş"
                prev = h
        return True, "günlük bütün"


def ingest(src_dir, raw_dir, ledger_csv, custody: Custody, source_label="kendi faturalari",
           exts=(".pdf",)):
    """Kaynak klasördeki dosyaları salt okunur arşive alır ve delil kaydına yazar.

    Aynı özete sahip ikinci dosya kopya olarak işaretlenir, arşive tekrar alınmaz.
    Dönüş: delil kaydı satırları (list[dict]).
    """
    os.makedirs(raw_dir, exist_ok=True)
    rows, seen = [], {}
    if os.path.exists(ledger_csv):
        with open(ledger_csv, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows.append(r)
                if r["status"] == "arsivlendi":
                    seen[r["sha256"]] = r["evidence_id"]
    n = sum(1 for r in rows if r["status"] == "arsivlendi")
    for name in sorted(os.listdir(src_dir)):
        src = os.path.join(src_dir, name)
        if not os.path.isfile(src):
            continue
        h = sha256_file(src)
        row = {"original_name": name, "sha256": h, "size": os.path.getsize(src),
               "acquired_utc": _now(), "source": source_label}
        if not name.lower().endswith(exts):
            row.update(evidence_id="", status="kapsam_disi", note="PDF degil")
        elif h in seen:
            row.update(evidence_id=seen[h], status="kopya", note=f"{seen[h]} ile ayni ozet")
        else:
            n += 1
            eid = f"E{n:04d}"
            dst = os.path.join(raw_dir, f"{eid}.pdf")
            shutil.copy2(src, dst)
            if sha256_file(dst) != h:
                raise RuntimeError(f"kopyalama sonrası özet uyuşmuyor: {name}")
            os.chmod(dst, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)  # salt okunur
            seen[h] = eid
            row.update(evidence_id=eid, status="arsivlendi", note="")
        rows.append(row)
        custody.log("edinim", **{k: row[k] for k in ("original_name", "sha256", "evidence_id", "status")})
    fields = ["evidence_id", "original_name", "sha256", "size", "acquired_utc", "source", "status", "note"]
    with open(ledger_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return rows


def verify_archive(raw_dir, ledger_csv):
    """Arşivdeki her dosyanın özetini delil kaydıyla karşılaştırır."""
    bad = []
    with open(ledger_csv, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["status"] != "arsivlendi":
                continue
            p = os.path.join(raw_dir, f"{r['evidence_id']}.pdf")
            if not os.path.exists(p) or sha256_file(p) != r["sha256"]:
                bad.append(r["evidence_id"])
    return bad


def working_copy(raw_dir, eid, work_dir, custody: Custody):
    """Analiz için kopya oluşturur; ham dosyaya asla yazılmaz."""
    os.makedirs(work_dir, exist_ok=True)
    src = os.path.join(raw_dir, f"{eid}.pdf")
    dst = os.path.join(work_dir, f"{eid}.pdf")
    shutil.copyfile(src, dst)
    os.chmod(dst, 0o644)
    custody.log("calisma_kopyasi", evidence_id=eid, sha256=sha256_file(dst))
    return dst
