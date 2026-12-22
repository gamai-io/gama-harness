# Kako premjestiti alat u `gama_tools/` (SPLIT faza 3)

Dokazani obrazac (kalkul): **registar presreće → modul drži logiku → harness delegira**.

## Koraci
1. **Napravi test prije selidbe** (`tests/verify_<domen>.py`) sa 3–5 tvrdnji koje ne zavise od internih detalja.
2. **Kopiraj funkciju** u `gama_tools/<domen>.py`. Sve što je koristila iz monolita pretvori u **parametre** (dependency injection), npr.:
   - `num=` (parser brojeva),
   - `workdir=` (radni direktorij),
   - `on_docx=` (callback za pamćenje zadnjeg docx),
   - `cur_sid=` (funkcija za sid).
3. **Harness delegira**:
   ```python
   def kalkul(...):
       from gama_tools.math_tools import kalkul as _k
       return _k(..., num=_ponuda_num)
   ```
4. **Registruj** (`_register_domain_tools`) ako alat ide kroz `exec_tool`.
5. **Pusti** `bash tests/run_all.sh --quick` + canary. Ako padne — revert, ne „popravljaj u hodu“.
6. **Sync**: `gama_tools/` nije u tarball `FILES`; prenosi se rsync-om. Ako modul fali na čvoru, harness radi po starom (import je u `try/except`).

## Sledeći domen: `doc`
`make_doc` zavisi od: `_u8_deep`, `WORKDIR`, `json/os`, `_LAST_DOCX_SID`, `_cur_sid_now`, `gama_make_doc.py` skripte.
Predlog potpisa:
```python
def make_doc(kind="docx", title=None, paras=None, cols=None, rows=None, spec=None, table=None, *,
             u8_deep, workdir, on_docx, cur_sid): ...
```
Test: napravi docx sa tabelom → fajl postoji, `tables>=1`, `file_marker` tačan.

## Zabrane
- Ne mijenjati ponašanje u istom commitu (samo selidba).
- Ne dirati `p0_gate`, `_MUTATING`, approval flow bez posebnog testa.
- Ne premještati `run_agent` (faza 4) bez karakterizacionih transkripata.
