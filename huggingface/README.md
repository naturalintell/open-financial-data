# Hugging Face dataset

[naturalinc/open-financial-data](https://huggingface.co/datasets/naturalinc/open-financial-data) holds more than 100 of the directory's sources as Parquet: text in one schema, tables with the publisher's columns.

This folder is the text extraction. It turns what `./ofd fetch` downloaded into plain-text records:

```bash
./ofd fetch fomc-documents                # download a source into data/<source>/
python3 huggingface/build.py fomc-documents   # records: data/_hf/data/<source>/part-*.jsonl.gz
python3 huggingface/build.py --show fomc-documents
```

| File | What it does |
|---|---|
| `build.py` | One parser per US regulatory and central-bank text source; lists them at `SOURCES`. PDFs need `pdftotext` (poppler) on the path. |
| `textkit.py` | HTML and PDF to plain text. |

Every record has nine string fields: `id`, `source`, `doc_type`, `title`, `date`, `author`, `citation`, `url`, `text`.

The Parquet conversion, the table sources and the dataset card are built by the scripts in the dataset repository's [`tools/`](https://huggingface.co/datasets/naturalinc/open-financial-data/tree/main/tools) folder, one short script per source. They need `pyarrow`, so they live there and not in this repo, which is standard-library only.
