const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  AlignmentType, LevelFormat, HeadingLevel, BorderStyle, WidthType,
  ShadingType, PageNumber, Header, Footer, PageBreak,
} = require("docx");

const CONTENT_W = 9360;
const NAVY = "1F3B57", BLUE = "2C5F8A", MUTED = "6B7681", BODY = "222629";
const HEAD_FILL = "1F3B57", ALT_FILL = "F2F5F8";
const bd = { style: BorderStyle.SINGLE, size: 1, color: "D7DEE6" };
const cellBorders = { top: bd, bottom: bd, left: bd, right: bd };

function h1(text) {
  return new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)] });
}
function h2(text) {
  return new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
}
function p(runs) {
  const children = typeof runs === "string" ? [new TextRun(runs)] : runs;
  return new Paragraph({ spacing: { after: 140 }, children });
}
function bullet(runs, level = 0) {
  const children = typeof runs === "string" ? [new TextRun(runs)] : runs;
  return new Paragraph({ numbering: { reference: "b", level }, spacing: { after: 70 }, children });
}
function strong(t) { return new TextRun({ text: t, bold: true }); }
function txt(t) { return new TextRun(t); }

function cell(content, { head = false, w, fill } = {}) {
  const runs = Array.isArray(content) ? content
    : [new TextRun({ text: String(content), bold: head, color: head ? "FFFFFF" : BODY, size: head ? 18 : 19 })];
  return new TableCell({
    borders: cellBorders,
    width: w ? { size: w, type: WidthType.DXA } : undefined,
    shading: { fill: head ? HEAD_FILL : (fill || "FFFFFF"), type: ShadingType.CLEAR },
    margins: { top: 70, bottom: 70, left: 110, right: 110 },
    children: [new Paragraph({ children: runs })],
  });
}
function table(headers, rows, widths) {
  const headRow = new TableRow({
    tableHeader: true,
    children: headers.map((h, i) => cell(h, { head: true, w: widths[i] })),
  });
  const body = rows.map((r, ri) => new TableRow({
    children: r.map((c, i) => cell(c, { w: widths[i], fill: ri % 2 ? ALT_FILL : "FFFFFF" })),
  }));
  return new Table({ width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: widths, rows: [headRow, ...body] });
}

const doc = new Document({
  styles: {
    default: { document: { run: { font: "Calibri", size: 21, color: BODY } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 26, bold: true, font: "Calibri", color: NAVY },
        paragraph: { spacing: { before: 260, after: 120 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 22, bold: true, font: "Calibri", color: BLUE },
        paragraph: { spacing: { before: 160, after: 80 }, outlineLevel: 1 } },
    ],
  },
  numbering: {
    config: [{ reference: "b", levels: [
      { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 420, hanging: 240 } } } },
    ]}],
  },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({
      alignment: AlignmentType.RIGHT,
      border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "C9D4DF", space: 4 } },
      children: [new TextRun({ text: "HOA Simplified DataHub", color: MUTED, size: 16 })],
    })] }) },
    footers: { default: new Footer({ children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: "Page ", size: 16, color: MUTED }),
                 new TextRun({ children: [PageNumber.CURRENT], size: 16, color: MUTED })],
    })] }) },
    children: [
      new Paragraph({ spacing: { after: 40 }, children: [new TextRun({ text: "HOA Simplified DataHub", bold: true, size: 32, color: NAVY })] }),
      new Paragraph({ spacing: { after: 30 }, children: [new TextRun({ text: "Schema design and data-cleaning notes", size: 22, color: BLUE })] }),
      new Paragraph({ spacing: { after: 220 }, children: [new TextRun({ text: "Summit Ridge Community Management case study  |  Prepared by Hisan Usman", italics: true, color: MUTED, size: 18 })] }),

      h1("1. Overview"),
      p("This note explains how I built the HOA Simplified DataHub and the thinking behind the main decisions. The starting point was three CSV exports — associations, board members, and vendors — that were inconsistent in the ways a first client export usually is: mixed date formats, money stored as text with dollar signs and commas, several spellings of the same state, blanks and “N/A” values, one duplicated row, and vendors that appeared more than once under slightly different names."),
      p("The objective was to turn that into a clean, normalized Postgres database on Supabase, and then to put one practical AI workflow on top of it. The work divides into three parts, following the brief: the schema, the ingestion and cleaning, and a one-page profile that reads directly from the database."),

      h1("2. Schema design"),
      p("I modeled four things: associations, board members, vendors, and the relationship between associations and vendors. The tables are kept in third normal form, with a junction table for the many-to-many relationship and a small audit table for data-quality issues."),
      table(
        ["Table", "Purpose"],
        [
          ["associations", "One row per HOA (the master list)."],
          ["board_members", "Board roster, each row linked to an association."],
          ["vendors", "One row per real company after de-duplication."],
          ["association_vendors", "Junction table linking vendors to the associations they serve."],
          ["data_quality_flags", "Issues that were flagged for review rather than silently changed."],
          ["v_association_one_pager", "A view that assembles a full profile (HOA, board, vendors, flags) in one query."],
        ],
        [3000, 6360]
      ),
      p([txt("A few decisions are worth calling out:")]),
      bullet([strong("Keys. "), txt("Every table uses a surrogate integer primary key, but the associations table also keeps hoa_code as a unique business key, because both the source files and the vendor sign-ups refer to associations by that code.")]),
      bullet([strong("The vendor relationship. "), txt("The brief asked about this specifically. A vendor can serve several associations, an association uses several vendors, and some vendors serve none yet. The junction table captures all three cases cleanly: a vendor that serves nobody simply has no rows in it, and I mark those records with a status of “prospect” so they are easy to find without resorting to nulls or placeholder rows.")]),
      bullet([strong("Real types, not text. "), txt("Dues and reserve balances are stored as numeric values, dates as real dates, and the fiscal year-end as a month number guarded by a check constraint. Where a reserve-study date was only given to the month, I store the first of that month and record a precision marker so it is never mistaken for an exact date.")]),
      bullet([strong("Integrity. "), txt("Foreign keys tie the child tables back to associations, enumerated fields such as board role and vendor status are constrained, and a unique constraint on the board table structurally prevents the duplicated row from re-entering.")]),
      bullet([strong("An audit trail. "), txt("Rather than quietly “fixing” anything ambiguous, the loader records it in the data_quality_flags table. This keeps the cleaning transparent and provided the material for the notes that follow.")]),

      new Paragraph({ children: [new PageBreak()] }),
      h1("3. Data ingestion and cleaning"),
      p("All three files are loaded by a Python script that cleans the values, de-duplicates the vendors, and records the flags. The load runs as a single transaction that clears and re-populates the data tables, which makes it safe to run again — re-running produces exactly the same result. The files are a one-off export rather than a live feed, so this was simpler and safer than incremental updates."),
      h2("3.1 Field-level cleaning"),
      table(
        ["Field", "Examples in the source", "How I handled it"],
        [
          ["Money", "$285.00, 310, $0, 61,200", "Strip the dollar sign and commas, store as a number. A $0 reserve is kept but flagged."],
          ["Reserve balance", "N/A, TBD, blank", "Stored as empty and flagged, since the figure is genuinely unknown."],
          ["Dates", "2023-04-12, 01/01/2025, 04/2022, March 2024", "Parsed across formats. Month-only dates become the first of that month, with a precision marker."],
          ["State", "CA, Calif., California", "Standardized to CA."],
          ["Fiscal year end", "December, 12, blank", "Stored as a month number (1–12); blank left empty."],
          ["Unit count", "blank", "Left empty and flagged."],
          ["Reserve study (yes/no)", "Yes, yes, No", "Stored as a true/false value and cross-checked against the study date."],
          ["Board term end", "blank", "Treated as an open, current term."],
          ["Emails", "blank, mixed case", "Lower-cased; blanks left empty and flagged."],
        ],
        [1850, 3310, 4200]
      ),
      h2("3.2 De-duplicating the vendors"),
      p("The vendors needed the most judgement. The same company appears several times with different spellings, phone formats, and suffixes — for example “Bright Path Landscaping” and “Bright Path Landscaping LLC” — and each occurrence sometimes lists a different set of associations. I group rows that share any one of three signals: the email address, the phone number compared on digits only, or the company name with business suffixes removed. Each group collapses into a single vendor; I take the union of the associations and service areas across its rows, and treat a certificate of insurance as on file if any of the merged rows said so. This reduced 14 rows to 10 real companies, including these three merges:"),
      table(
        ["Canonical vendor", "Rows merged", "Associations served (combined)"],
        [
          ["Bright Path Landscaping", "3", "SR-01, SR-04, SR-07, SR-10"],
          ["Coastline Plumbing", "2", "SR-04, SR-07, SR-10"],
          ["Reliable Electrical Services", "2", "SR-01"],
        ],
        [3100, 1400, 4860]
      ),
      h2("3.3 Prospects"),
      p("Four vendors — Evergreen Tree Care, Summit Roofing Co., GreenLeaf Pest Control, and ClearView Window Cleaning — serve no association yet. They are kept with a status of “prospect” and no links in the junction table, so they remain on record for future use without appearing on any association’s vendor list."),
      h2("3.4 What I flagged rather than fixed"),
      p("I was deliberate about the difference between a cosmetic fix and a judgement call. Trimming whitespace, lower-casing an email, or removing a dollar sign is cosmetic, so I simply did it. Anything lossy or ambiguous — a reserve balance of “TBD” or “N/A”, a $0 reserve, a study date with no day, a missing email — is converted where it makes sense but also recorded as a flag, so a person can review it later. The load produced 45 such flags:"),
      table(
        ["Flag", "Count", "Meaning"],
        [
          ["open_term", "19", "Board term end was blank, so the term is treated as current."],
          ["missing_email", "8", "A board member has no email on file."],
          ["prospect", "4", "Vendor serves no association yet."],
          ["missing_board_email", "3", "An association has no board email."],
          ["merged_duplicates", "3", "Vendor variants were merged into one record."],
          ["missing_unit_count", "2", "Unit count was absent."],
          ["reserve_na", "2", "Reserve balance was “N/A”."],
          ["study_date_month_only", "2", "Only the month and year of the study were known."],
          ["duplicate_row", "1", "An exact duplicate board row was dropped."],
          ["reserve_tbd", "1", "Reserve balance was “TBD”."],
        ],
        [3000, 1100, 5260]
      ),

      new Paragraph({ children: [new PageBreak()] }),
      h1("4. The one-page profile"),
      p("The profile reads live from the database, never from the CSVs or hard-coded values, so it always reflects the current state of the data. For a chosen association it pulls the identity details, the financial snapshot, the board roster, the vendors (through the junction), and any flags, all from a single view created for the purpose."),
      p([txt("The written “Summary / areas to watch” section is produced by an open-source model, Llama 3.3 70B, through the Hugging Face Inference API. I kept the model on a deliberately short leash. The findings themselves — a missing reserve study, thin reserves relative to the number of units, an incomplete board, vendors without insurance — are worked out in code. The model only turns those facts into a readable paragraph and is told not to introduce any figures of its own. If the model is unavailable, the same findings are rendered as plain text instead, so the page never breaks.")]),
      p("Missing data is shown plainly, for example “Reserve study: not on file” rather than a blank, so a gap reads as a gap rather than an oversight."),
      h2("4.1 How it is delivered"),
      bullet([strong("Web application. "), txt("A FastAPI app, deployed on Hugging Face Spaces, where you select an association and read its profile. It includes a switcher for three visual themes and a “Save PDF” option that uses the browser’s own print-to-PDF with a dedicated print layout. A specific profile can also be shared by URL.")]),
      bullet([strong("Command line. "), txt("The same profile can be generated as a standalone HTML (or PDF) file from a short script, which is convenient for batch use.")]),

      h1("5. How I used AI tools"),
      p("This is an AI specialist exercise, so I used AI tools throughout, and I want to be clear about the division of work."),
      p([txt("I owned the strategy and the architecture. I planned the overall approach, designed the data model, decided the cleaning rules, chose to flag ambiguous values rather than silently change them, settled on de-duplicating vendors by email, phone, and name, chose an open-source model over a hosted one, and decided how and where to deploy.")]),
      p([txt("I used Claude Code as the implementation partner for the work below that level — writing the SQL and Python, building the web front end, drafting this document, and carrying out the mechanical steps of loading the data and deploying the application. I reviewed its output and corrected it where needed. A few examples:")]),
      bullet("I checked the vendor de-duplication against the raw files to confirm the right companies were merged and the association links were complete."),
      bullet("I insisted the language model be constrained to the figures already computed, so the summary could not invent numbers."),
      bullet("I directed the connection to use Supabase’s IPv4 pooler once the direct connection could not be reached from the hosting platform."),
      bullet("I validated the cleaning decisions — the handling of $0 and “TBD” reserves, month-only dates, and the duplicated board row — against the original data."),

      h1("6. Deliverables"),
      table(
        ["Item", "Location"],
        [
          ["Database (schema, data, view)", "Supabase project"],
          ["One-page profile web app", "Hugging Face Spaces (live URL)"],
          ["Source code (ETL, generator, web app)", "GitHub repository"],
          ["Example profiles", "Generated HTML for a complete and a sparse association"],
          ["This document", "Schema and cleaning rationale"],
        ],
        [3600, 5760]
      ),
    ],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("docs/rationale.docx", buf);
  console.log("Wrote docs/rationale.docx", buf.length, "bytes");
});
