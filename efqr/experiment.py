"""H3 deneyi: göstergelerin saldırgan düzeyine göre sınanması ve B1–A3 ayırt edilebilirlik testi."""
import json
import numpy as np, pandas as pd
from scipy.stats import binomtest
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from . import indicators as ind

NEG = ["O", "B1", "B2", "B3", "B4", "B4b"]
POS = ["A0", "A1", "A2", "A3", "A4"]


def add_indicators(df):
    df = df.copy()
    origs = df[df.kind == "O"].to_dict("records")
    profiles = ind.build_profiles(origs)
    pd_, pq_, pdiff = [], [], []
    for r in df.to_dict("records"):
        a, b, d = ind.profile_check(r, profiles)
        pd_.append(a); pq_.append(b); pdiff.append(",".join(d))
    df["prof_doc_mismatch"], df["prof_qr_mismatch"], df["prof_diffs"] = pd_, pq_, pdiff
    ev = pd.DataFrame([ind.evaluate(r) for r in df.to_dict("records")], index=df.index)
    return pd.concat([df, ev], axis=1), profiles


def boot_ci(df_kind, col, n=2000, seed=0):
    """Kaynak belge bazında gruplanmış bootstrap %95 güven aralığı."""
    rng = np.random.default_rng(seed)
    g = df_kind.groupby("source")[col].mean()
    if len(g) == 0:
        return (np.nan, np.nan)
    vals = g.values
    bs = [rng.choice(vals, len(vals)).mean() for _ in range(n)]
    return float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))


def indicator_table(df):
    rows = []
    neg = df[df.kind.isin(NEG)]
    for name, grp, desc, _ in ind.INDICATORS:
        r = {"gosterge": name, "grup": grp, "aciklama": desc}
        v = neg[name].dropna()
        fp, n = int(v.sum()), len(v)
        r["benign_fp"], r["benign_n"] = fp, n
        r["benign_fpr"] = fp / n if n else np.nan
        r["derece"], r["fpr_ust95"] = ind.grade(fp, n)
        for k in NEG + POS:
            vv = df[df.kind == k][name].dropna()
            r[k] = round(vv.mean(), 3) if len(vv) else np.nan
            r[f"{k}_n"] = len(vv)
        rows.append(r)
    return pd.DataFrame(rows)


def score(df, cols):
    return df[cols].fillna(False).astype(int).sum(axis=1)


def detection_at_fpr(df, cols, targets=(0.01, 0.05)):
    """Toplam gösterge skoru için, masumlardaki yanlış alarm <= hedef olacak eşikte tespit oranları."""
    s = score(df, cols)
    neg = s[df.kind.isin(NEG)]
    out = []
    for t in targets:
        thr = None
        for c in range(0, int(s.max()) + 2):
            if (neg >= c).mean() <= t:
                thr = c
                break
        row = {"hedef_fpr": t, "esik": thr, "gercek_fpr": float((neg >= thr).mean())}
        fp = int((neg >= thr).sum())
        row["fpr_ust95"] = ind.cp_upper(fp, len(neg))
        for k in POS:
            sub = df[df.kind == k].assign(det=(s[df.kind == k] >= thr).astype(int))
            lo, hi = boot_ci(sub, "det")
            row[k] = f"{sub.det.mean():.2f} [{lo:.2f}–{hi:.2f}]" if len(sub) else "—"
        out.append(row)
    return pd.DataFrame(out)


NUMERIC = ["file_size", "eof_count", "startxref_count", "incremental_updates", "n_objects", "n_pages", "n_fonts",
           "n_subset_fonts", "n_nonembedded_fonts", "dup_font_bases", "n_images", "n_annots", "text_chars",
           "overlap_text", "covered_text", "digit_only_fonts", "tail_amounts", "qr_version", "module_px", "img_w", "img_h", "img_eff_dpi", "pos_x",
           "pos_y", "size_rel", "qr_text_mismatches", "arith_errors"]
BOOLS = ["xref_table", "xref_stream", "objstm", "linearized", "has_xmp", "has_id", "id_equal",
         "xmp_info_mismatch", "std_font_added", "json_ok", "mod_differs", "creation_before_invoice"]


def b1_vs_a3(df, seed=0):
    """Merkez soru: temiz yeniden dışa aktarılmış sahte (A3), masum 'PDF olarak yazdır'dan (B1) ayrılabilir mi?"""
    sub = df[df.kind.isin(["B1", "A3"])].copy()
    pairs = sub.groupby("source").kind.nunique()
    sub = sub[sub.source.isin(pairs[pairs == 2].index)]
    y = (sub.kind == "A3").astype(int).values
    X = sub[NUMERIC + BOOLS].apply(pd.to_numeric, errors="coerce").astype(float).fillna(-1).values
    groups = sub.source.values
    res = {"n_cift": int(len(sub) / 2)}
    # 1) gösterge bazında McNemar (eşleştirilmiş)
    mc = {}
    for name, *_ in ind.INDICATORS:
        p = sub.pivot(index="source", columns="kind", values=name)
        if p.isna().all().any():
            continue
        p = p.fillna(False).astype(bool)
        b = int((p.A3 & ~p.B1).sum()); c = int((~p.A3 & p.B1).sum())
        pv = binomtest(b, b + c, 0.5).pvalue if b + c else 1.0
        mc[name] = {"A3_var_B1_yok": b, "B1_var_A3_yok": c, "p": round(pv, 4)}
    res["mcnemar"] = mc
    # 2) tüm özniteliklerle sınıflandırıcı, kaynak bazında gruplu çapraz doğrulama
    for nm, model in [("lojistik", make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))),
                      ("rastgele_orman", RandomForestClassifier(300, random_state=seed))]:
        prob = np.zeros(len(y))
        for tr, te in GroupKFold(5).split(X, y, groups):
            model.fit(X[tr], y[tr])
            prob[te] = model.predict_proba(X[te])[:, 1]
        auc = roc_auc_score(y, prob)
        rng = np.random.default_rng(seed)
        srcs = np.unique(groups)
        idx = {s: np.where(groups == s)[0] for s in srcs}
        bs = []
        for _ in range(1000):
            take = np.concatenate([idx[s] for s in rng.choice(srcs, len(srcs))])
            if len(set(y[take])) == 2:
                bs.append(roc_auc_score(y[take], prob[take]))
        # permütasyon: çift içinde etiketleri rastgele değiştir
        perm = []
        for _ in range(200):
            yp = y.copy()
            for s in srcs:
                if rng.random() < 0.5:
                    yp[idx[s]] = 1 - yp[idx[s]]
            pp = np.zeros(len(y))
            for tr, te in GroupKFold(5).split(X, yp, groups):
                model.fit(X[tr], yp[tr])
                pp[te] = model.predict_proba(X[te])[:, 1]
            perm.append(roc_auc_score(yp, pp))
        p_perm = (1 + sum(a >= auc for a in perm)) / (1 + len(perm))
        res[nm] = {"auc": round(auc, 3), "auc_ci95": [round(np.percentile(bs, 2.5), 3), round(np.percentile(bs, 97.5), 3)],
                   "p_permutasyon": round(p_perm, 4)}
        if nm == "rastgele_orman":
            model.fit(X, y)
            imp = sorted(zip(NUMERIC + BOOLS, model.feature_importances_), key=lambda t: -t[1])[:8]
            res["onemli_oznitelikler"] = [(a, round(b, 3)) for a, b in imp]
    return res


def fingerprint_hypothesis(df):
    """İki katmanlı parmak izi: aynı düzenleyicinin orijinallerinde karekod özellikleri sabit mi, farklılar arasında ayırt edici mi?"""
    o = df[(df.kind == "O") & df.qr_found.astype(bool)]
    attrs = ["qr_ecc", "json_sig", "embed", "img_filter", "img_w", "producer"]
    multi = o.groupby("issuer").filter(lambda g: len(g) >= 2)
    within = {a: float(multi.groupby("issuer")[a].nunique().eq(1).mean()) for a in attrs}
    combo = o[attrs].apply(lambda c: c.map(str)).agg("|".join, axis=1)
    issuers_per_combo = o.assign(c=combo).groupby("c").issuer.nunique()
    return {"duzenleyici_sayisi": int(o.issuer.nunique()), "cok_belgeli_duzenleyici": int(multi.issuer.nunique()),
            "duzenleyici_ici_sabitlik": {a: round(v, 2) for a, v in within.items()},
            "farkli_profil_sayisi": int(combo.nunique()),
            "tek_duzenleyiciye_ozgu_profil_orani": round(float((issuers_per_combo == 1).mean()), 2),
            "profil_basina_ort_duzenleyici": round(float(issuers_per_combo.mean()), 2)}


def run(features_csv, out_dir):
    import os
    os.makedirs(out_dir, exist_ok=True)
    df = pd.read_csv(features_csv, low_memory=False, dtype={"issuer": str, "json_sig": str, "producer": str, "creator": str, "font_bases": str})
    df, profiles = add_indicators(df)
    shared = df.drop(columns=[c for c in ("bbox",) if c in df.columns]).copy()
    shared["issuer"] = shared["issuer"].map(lambda v: ind.hkey(v) if isinstance(v, str) and v else v)
    shared.to_csv(f"{out_dir}/gosterge_matrisi.csv", index=False)
    json.dump(profiles, open(f"{out_dir}/profiller.json", "w", encoding="utf-8"), ensure_ascii=False, default=str)
    it = indicator_table(df)
    it.to_csv(f"{out_dir}/gosterge_tablosu.csv", index=False)
    det = {b: detection_at_fpr(df, cols) for b, cols in ind.BASELINES.items()}
    for b, t in det.items():
        t.to_csv(f"{out_dir}/tespit_{b}.csv", index=False)
    cov = df[df.kind == "O"].prof_doc_mismatch.notna().mean()
    res = {"b1_a3": b1_vs_a3(df), "parmak_izi": fingerprint_hypothesis(df),
           "profil_kapsami_orijinal": round(float(cov), 2)}
    json.dump(res, open(f"{out_dir}/sonuclar.json", "w"), ensure_ascii=False, indent=1, default=str)
    return df, it, det, res
