"""Tüm dosyalar için öznitelik çıkarımı (paralel)."""
import os, json
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from . import features


def _one(args):
    path, meta = args
    try:
        f = features.extract_all(path)
        f.pop("_qr_data", None)
    except Exception as e:
        f = {"extract_error": repr(e)[:200]}
    f.update(meta)
    return f


def run(items, workers=2):
    with ProcessPoolExecutor(workers) as ex:
        return pd.DataFrame(list(ex.map(_one, items, chunksize=4)))
