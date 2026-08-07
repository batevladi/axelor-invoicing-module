# Axelor Invoice Generator

Bulgarian bilingual invoice PDF generator for Axelor Open Suite. External tool that fetches data from Axelor REST API and renders PDF using Python + WeasyPrint, avoiding Axelor's complex BIRT templates.

## Key Decisions

### Tax Calculation — Axelor is the Single Source of Truth
- **No tax calculations in the PDF generator** — all amounts (net, tax, gross) come directly from Axelor
- Tax breakdown comes from `invoiceLineTaxList` (per-rate summary) on the invoice
- The `inAti` (price includes tax) approach in Axelor produces more accurate results than entering net prices and calculating tax forward

### Tax Legal Basis — Config-Driven from Tax Codes
- Reverse charge / legal basis text is driven by the **Axelor tax code** on invoice lines, not the customer zone
- Tax codes are mapped to legal text in `invoice_rules.json` → `tax_legal_basis` section
- To add a new tax reason: add a line to `tax_legal_basis` — no code changes needed

### Invoice Line Description — Optional Sub-Label
- If an invoice line has a `description` field set in Axelor, it renders below the product name in smaller, lighter text (7.5pt, #777)
- Used to distinguish entries that would otherwise look duplicated (e.g., "SCL - February 2026" vs "OHS - February 2026" under identical service names)
- Lines without a description render exactly as before — no visual change

### Deal Description — Auto-Derived from Product Types
- If invoice has a note field set, that takes priority
- Otherwise, derived from product types on the invoice lines:
  - All services → "Консултантска дейност / Consulting activity"
  - All products (storable/non-storable) → "Търговска дейност / Trading activity"
  - Mixed → "Консултантска и търговска дейност / Consulting and trading activity"
- Product type comes from `productTypeSelect` on the Axelor product record

### МОЛ (Director/Contact) Resolution
- **Customer МОЛ:** Invoice's `contactPartner` field → falls back to customer partner's main contact (`isMainContact=True` in `contactPartnerSet`)
- **Supplier МОЛ:** Company partner's main contact (`isMainContact=True` in `contactPartnerSet`)
- **Signature (Съставил):** Same as supplier МОЛ — the company's key contact
- Contact name formatted as "FirstName LastName" (not the Axelor "P0004 - LastName FirstName" format)

### Invoice Format — Three Tax Zones
Customer VAT prefix determines formatting automatically via `invoice_rules.json`:

| Zone | VAT Prefix | VAT Line | € Symbol | Place of Deal |
|---|---|---|---|---|
| **domestic** (BG) | `BG...` | `ДДС / VAT {rate}%:` with amount | Yes | СОФИЯ / SOFIA, България / Bulgaria |
| **eu** | `AT/BE/DE/FR/...` | `ДДС / VAT 0%: 0` | No | СОФИЯ |
| **non_eu** | `GB/US/...` or none | `ДДС / VAT: --` | Yes | СОФИЯ / SOFIA, България / Bulgaria |

### Multi-Currency — Driven by the Axelor Invoice Currency
- Symbol, totals labels ("Net Amount in GBP") and the Словом line all follow
  `invoice.currency.code`; zone and currency are independent (Sea Containers is a GB
  partner invoiced in EUR; Stallard is GB invoiced in GBP)
- Bulgarian nouns, gender and symbols live in `invoice_rules.json` → `currencies`
- **Axelor's `/fetch` ignores its `fields` list for nested relations** — `currency`
  arrives as `{code, name, id}` with no `symbol`, so symbols come from `invoice_rules.json`
- Foreign-currency invoices carry a `Равностойност / Equivalent in EUR` row plus a
  derived exchange rate; base and VAT equivalents appear only when VAT != 0 (ЗДДС чл.114)
- Every equivalent row is gated on its own amount, not on the block as a whole — Axelor
  can leave the `company*Total` fields partially patched. A missing чл.114 row is
  acceptable, a false `€0.00` one is not
- Adding a currency is a JSON edit; an unlisted currency degrades to its ISO code

### Tests
- `invoice-generator/tests/` — pytest, 137 tests. Run with
  `cd invoice-generator && python3 -m pytest tests -q`
- `conftest.py` puts the module on `sys.path` so tests run from any directory
- `TEST_INVOICES` fixtures `uk`/`eu`/`gb`/`bg` deliberately carry **no** `currency` key —
  they are the EUR regression guard. Do not add one.

### Desktop App
- **GTK4 + Adwaita GNOME app** for invoice generation
- Server selector (production/local) with auto-switching of config and output folder
- Invoice search/list from Axelor API with multi-select
- Configurable PDF output folder (defaults from `.env.*` files, overridable via browse)
- Auto-opens generated PDF in system viewer (Evince via `Gtk.show_uri`) after generation
- Launched from GNOME ("Axelor Invoice Generator"); the .desktop entry runs
  `/opt/axelor/invoice-generator/invoice_app.py`, a symlink to this project directory
- **Important:** Desktop app runs code in memory — must be restarted after code changes

### Stamp/Signature
- Extracted from original invoice PDFs but quality was poor
- **TODO:** User will supply a better stamp image — place at `assets/stamp_signature.png` (transparent PNG) and re-enable in template

## Architecture

```
Axelor ERP (Docker)          Invoice Generator
┌──────────────────┐         ┌─────────────────────────┐
│ Axelor App :8080 │◄──API──►│ generate_invoice.py     │
│ PostgreSQL :5432 │         │ invoice_rules.json      │
└──────────────────┘         │ .env.production/.local  │
  All calculations           └──────┬──────────────────┘
  done here                         │
                              ┌─────┴─────┐
                              │           │
                         CLI tool    GTK4 Desktop App
                    generate_invoice  invoice_app.py
                              │           │
                              ▼           ▼
                         PDF Invoice  PDF + Preview
                    (Bulgarian bilingual)
```

## Data Flow

1. **Totals:** `exTaxTotal`, `taxTotal`, `inTaxTotal` from invoice record
2. **Tax breakdown:** `invoiceLineTaxList` → per-rate base, tax amount, tax code
3. **Legal basis:** Tax code → `invoice_rules.json` → `tax_legal_basis` mapping
4. **Customer МОЛ:** Invoice `contactPartner` → fallback: customer partner's main contact
5. **Supplier МОЛ:** Company partner's main contact (`isMainContact=True`)
6. **Bank details:** Invoice `companyBankDetails` → fallback: company's first bank account
7. **Deal description:** Invoice `note` → fallback: auto-derived from line product types
8. **Zone formatting:** Customer VAT prefix → `invoice_rules.json` → `tax_zones`

## Infrastructure

### Axelor Tax Configuration on Production
- **BG_SALES_20P** — Standard rate sale (20%) — set as default `customerSalesTax`
- **BG_SALES_EU** — Sales to EU customers (0%)
- **BG_SALES_EXPORT** — Zero rated export sale (0%)
- All three have `activeTaxLine` linked (required for Axelor to calculate tax)
- Product prices should be entered **VAT-inclusive** (`inAti=True`) for best accuracy

### Axelor Companies on Production
- **Company 1:** Бихайв Хоспиталити ООД // Beehive Hospitality LTD
  - Partner ID 2, VAT BG202984336, Reg 202984336, Phone +359 2 439 1563
  - Key contact: Vladimir Martinov (Partner ID 4, `isMainContact=True`)
  - Bank: BG91PRCB92301447324310, ProCredit Bank, PRCBBGSF
- **Company 2:** Кукибайт ООД // Cookiebite Ltd
  - Partner ID 3, not VAT registered, Reg 207621951, Phone +359 2 439 1563
  - No contacts set up yet
  - Bank: BG93PRCB92301453424701, ProCredit Bank, PRCBBGSF
- Invoice numbering: starts at 0000000386 (10-digit, no prefix)

### Axelor Credentials
- Admin: `admin` / `admin` (set during DB seed, NOT from APP_PASS env var)
- Production PostgreSQL: `axelor` / `Axel0r_Pr0d!28`

## Project Structure

```
invoice-generator/
├── generate_invoice.py          # Axelor client, fetch, HTML/PDF render, CLI
├── rules.py                     # Paths + invoice_rules.json loader
├── currency.py                  # Currency resolution + ЗДДС чл.114 equivalent policy
├── bg_words.py                  # Bulgarian number-to-words (standalone, no I/O)
├── fixtures.py                  # Offline TEST_INVOICES for --test
├── invoice_app.py               # GTK4 GNOME desktop app
├── invoice_rules.json           # Tax zone rules + tax legal basis mapping
├── .env.production              # Production: URL, credentials, output folder
├── .env.local                   # Local: URL, credentials, output folder
└── assets/
    ├── stamp_signature.png      # Stamp overlay (TODO: replace with better image)
    └── stamp_image_0.jpeg       # Original extracted stamp (poor quality)
```

## Commands

```bash
# --- CLI ---
# NOTE: there are no /usr/local/bin symlinks for these — run them directly.
python3 generate_invoice.py --invoice-id 1                 # From production (default)
python3 generate_invoice.py --invoice-id 1 --server local  # From local Axelor
python3 generate_invoice.py --invoice-id 1 -o ~/inv.pdf    # Custom output
python3 generate_invoice.py --all-tests                    # All 5 variants
python3 generate_invoice.py --test --variant gbp           # Single test (GBP export)

# --- Desktop App ---
python3 invoice_app.py                         # Launch from terminal
# Or search "Axelor Invoice Generator" in GNOME Activities
```

## PDF Output Folders

Configured in `.env.*` files:
- **Production:** `~/Documents/Invoices/Production/`
- **Local:** `~/Documents/Invoices/Local/`

## Bugs Fixed / Lessons Learned

- **PDF Open from GTK app:** `subprocess.Popen(xdg-open)` silently fails from GTK context — use `Gtk.show_uri()` instead
- **Partner names:** Axelor `fullName` includes sequence prefix ("P0001 - Name") — always use `name` field for display
- **Desktop app caches code in memory:** After code changes, must kill and restart the app process
- **Axelor tax not calculating:** `activeTaxLine` must be set on each Tax record — without it, Axelor silently uses 0%
- **Axelor `contactPartner` often null:** Invoice `contactPartner` is not auto-populated — need fallback to partner's `contactPartnerSet` with `isMainContact=True`
- **Null safety in API responses:** Axelor returns `None` not `{}` for empty relations — always use `(field or {}).get()` pattern
- **`partnerTaxNbr` null on invoices:** Axelor stores the key with value `None` (not absent) — `dict.get(key, default)` returns `None` instead of the fallback. Must use `inv.get("partnerTaxNbr") or partner.get("taxNbr") or ""` pattern for all tax/registration fields
- **Decimal types from API:** Axelor returns numbers as strings — must convert with `Decimal(str(value))`
- **`description_default` in zone rules:** Was a leftover fallback that overrode product-type detection — removed in favour of dynamic detection
- **Symlink SCRIPT_DIR:** `os.path.abspath(__file__)` doesn't resolve symlinks — use `os.path.realpath(__file__)` when script is symlinked from `/usr/local/bin/`
- **`originDate` null on invoices:** Same null-safety issue as `partnerTaxNbr` — Axelor returns `None` not absent. Use `inv.get("originDate") or invoice_date` pattern. Falls back to invoice date.
- **`amount_in_words_bg` crashed at >= 1,000,000:** `_three_digits(1000)` indexed
  `hundreds[10]`. Fixed by proper милион/милиард scale groups
- **Bulgarian gender agreement:** only 1 and 2 inflect — masculine милион, feminine
  хиляда, and the final group takes the currency's gender ("два паунда" but "две Евро",
  "двадесет и една хиляди")
- **Negative totals:** `_int_to_words_bg` rejects them; `amount_in_words_bg` renders the
  magnitude with a "минус" prefix so a credit note cannot abort PDF generation
- **The `и` conjunction:** one `и` before the last atom of each group, plus one before a
  single-word final group. The old code only handled a final units digit, so "сто
  осемдесет" should have been "сто и осемдесет". Note `хиляда седемдесет и осем` was
  already correct — do not add a second `и`
- **Invoice 32 fetch throws `OptimisticLockException` on production:** pre-existing and
  record-specific; reproduces on the pre-change code too. Other invoices fetch fine
- **Date format from Axelor:** API returns `YYYY-MM-DD` but Bulgarian standard is `DD.MM.YYYY` — `format_date_bg()` converts all dates (invoice date + fiscal date) to Bulgarian format

## EU/Bulgarian Compliance Notes

- Bulgaria adopted Euro on January 1, 2026 — all amounts in EUR
- SAF-T compliance rolling out in 2026 for large enterprises
- No Bulgarian localization exists for Axelor (no CoA, no NRA VAT reports) — must be built
- Odoo has the most mature BG localization (`rosenvladimirov/l10n-bulgaria`) for reference

## Dependencies

- Python 3.12+
- `weasyprint` — HTML to PDF rendering
- `requests` — Axelor REST API client
- `PyGObject` (GTK4 + Adwaita) — desktop app UI
- `Pillow` — image processing (stamp)
- `PyMuPDF` — PDF image extraction

## TODO

- [ ] Supply better stamp/signature image (transparent PNG)
- [ ] Add batch invoice generation with date range filter
- [ ] Migrate GTK TreeView to ColumnView (remove deprecation warnings)
- [ ] Set up contacts for Cookiebite company
- [ ] Add product accounting accounts (saleAccount) for proper ventilation
- [ ] Set up email sending from generated PDFs (SMTP integration)
