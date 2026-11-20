# data

Per-session data as **Parquet**, documented in `DATASET.md` (data card, added with the first session).

```
data/
  raw/<session_id>/        sensor streams exactly as received (timestamped)
  processed/<session_id>/  derived signals (angles, features, labels)
```

**Never commit video.** Only pose landmarks extracted from it (data minimisation).
