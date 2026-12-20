# Security

## Reporting a problem

Please report security problems privately through GitHub: **Security → Report a vulnerability** on this repository. Do not open a public issue for them. You should get a reply within a week.

Things worth reporting:

- a fetcher that writes outside its output directory, or runs code it downloaded;
- a path by which a key from `.env` could reach a URL, a log or a committed `test.json`;
- a fetcher that works around an access control, or collects from a source whose terms forbid it.

## What the code does and does not do

- Fetchers only download. They never execute what they download, and archives are extracted with member paths checked against the destination.
- Keys live in `.env`, which is git-ignored. The test harness scrubs every `.env` value from `test.json` before writing it.
- The only personal detail the project ever sends is the contact address you put in `OFD_CONTACT`, and only to the hosts that require one (sec.gov, bls.gov).
- There are no dependencies beyond the Python standard library, so there is no supply chain to audit beyond this repository.

## Running fetchers safely

A fetcher is a Python script that makes network requests and writes files. Read one before you run it, as you would any script from the internet; they are short on purpose. A full run can download hundreds of gigabytes: check `fetch.full_fetch_notes` on the source page first.
