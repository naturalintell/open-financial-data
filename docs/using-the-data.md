# Using the data

The repository holds a page, a record and a small Python program for each source. You run the program and it downloads the data from the publisher to your computer. It needs Python 3.9 or newer and nothing else.

## Download a source

```bash
git clone https://github.com/naturalintell/open-financial-data
cd open-financial-data
./ofd search mortgage                                  # find a source
./ofd show hmda-loan-application-register              # license, size, coverage
./ofd fetch hmda-loan-application-register --limit 5   # a small sample
```

The files land in `data/hmda-loan-application-register/`, exactly as the publisher serves them. Leave out `--limit` for everything. A download that stops can be started again and carries on where it was. On Windows, write `python ofd` where these examples say `./ofd`.

## Find what you need

```bash
./ofd list --vertical central-banks --max-difficulty 2     # one category
./ofd list --kind text --redistribution yes --sort size    # text, largest first
./ofd plan --min-grade B                                   # ready, best first
```

Add `--json` to any of these to get one record per line for a script. The whole list is also a spreadsheet, [`catalog/sources.csv`](../catalog/sources.csv), and a JSON file, [`catalog/index.jsonl`](../catalog/index.jsonl).

## Load a sample from Hugging Face

Openly licensed sources are on [Hugging Face](https://huggingface.co/datasets/naturalinc/open-financial-data) as Parquet tables, so nothing has to be downloaded or parsed first:

```python
from datasets import load_dataset

fomc = load_dataset("naturalinc/open-financial-data", "fomc-documents", split="train")
print(fomc[0]["title"], fomc[0]["date"])
```

## Use it from Python

```python
import sys

sys.path.insert(0, "src")
from ofd import catalog, harness

record = catalog.load_source("fomc-documents")
print(record["license"]["name"], record["size"]["bytes_estimate"])
harness.run("fomc-documents", "data/fomc-documents", limit=5)
```

## Give it to a coding agent

Open the repository in Claude Code, Codex, Cursor or a similar tool and say what you want, for example: "Download every Fed and ECB speech since 2000 and tell me which licenses apply." [`AGENTS.md`](../AGENTS.md) tells the agent how to search, download and check licenses.

## Keys and your email address

Most sources need nothing. Some need a free key or a registration, which only a person can get: [the list, with steps](../catalog/setup.md). Keys go in a file called `.env`; copy [`.env.example`](../.env.example) to start.

sec.gov and bls.gov ask programs to say who is calling. Put your email address in `.env` as `OFD_CONTACT`. It is sent to those two sites and nowhere else.

## Before you republish

The data belongs to its publishers. Each page states the license as we read it: open, with conditions, unclear, or private use only. Read the publisher's own terms before you republish data or a model trained on it.
