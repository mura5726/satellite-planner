# サテライト設計シミュレーター

Streamlit 製のサテライト大会設計シミュレーター。

## ローカル実行

```bash
pip install -r requirements.txt
streamlit run app.py
```

## デプロイ

[Streamlit Community Cloud](https://share.streamlit.io) で `app.py` をメインファイルに指定してデプロイします。

> 注: `patterns/` 配下の保存データは実行環境では永続化されません（Streamlit Cloud のファイルシステムは揮発性のため）。
