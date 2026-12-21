# JOSS paper draft

`paper.md` and `paper.bib` are a draft submission to the
[Journal of Open Source Software](https://joss.theoj.org/). It has **not been submitted**.

## Where it stands against the JOSS rules

Checked on 18 December 2026 against the
[submission rules](https://joss.readthedocs.io/en/latest/submitting.html) and the
[review checklist](https://joss.readthedocs.io/en/latest/review_checklist.html) in force
since January 2026. A submission that fails any of the first four is desk rejected.

| Check | State |
| --- | --- |
| 1. More than six months public, with active development across them | Created 29 August 2026, so six months on 1 March 2027. The comparison tool itself started on 3 October 2026; the months before were the attribution study. |
| 2. Used for research, at least by the author | Only by the author, in the HELM and skin-lesion analyses in `docs/`. No paper, preprint or outside group uses it yet. |
| 3. Open-source practice (solo projects need several signs) | Tests, CI, documentation, CONTRIBUTING, support statement and changelog: yes. Tagged releases: none yet. Issues from others: none. |
| 4. Iterative development, not one burst | Weak. Most of the tool's features were added between 8 and 17 December 2026. |
| Installation | Works with one command from GitHub; not on PyPI yet (release workflow ready, not run). |
| Statement of need, state of the field, software design | In the paper. |
| Research impact statement | Present, but the evidence is the author's own analyses. |
| AI usage disclosure | Structure in place; the tools, versions and months must be filled in. |
| Length | 1,750 words before the disclosure is filled in; the limit is 1,750. |

## Before submitting

- Fill in the AI usage disclosure: every tool and model version since August 2026, the
  months used, and where (code, tests, documentation, paper). Only 25 commits, all from
  12 to 14 December 2026, carry an AI co-author line, so the disclosure cannot point to
  the commit history to show where AI was used.
- Confirm there are no competing interests (the Acknowledgements line).
- Check that the numbers still match the README and the trust report
  (`python trust/check.py`). Every journal and conference DOI was checked against
  Crossref and every arXiv DOI resolved on 16 December 2026; `Berger1982` was added and
  checked on 18 December 2026.
- Preview the PDF with the JOSS
  [draft action](https://github.com/openjournals/openjournals-draft-action) or the
  submission page's preview, then submit at https://joss.theoj.org/papers/new.
