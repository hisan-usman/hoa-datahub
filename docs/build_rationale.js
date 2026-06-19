const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell,
  AlignmentType, LevelFormat, HeadingLevel, BorderStyle, WidthType,
  ShadingType, ExternalHyperlink, PageNumber, Header, Footer, PageBreak,
} = require("docx");

const CONTENT_W = 9360;
const border = { style: BorderStyle.SINGLE, size: 1, color: "CCCCCC" };
const borders = { top: border, bottom: border, left: border, right: border };
const HEAD_FILL = "1F3B57";
const ALT_FILL = "F2F5F8";

function h1(text) {
  return new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(text)] });
}
function h2(text) {
  return new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(text)] });
}
function p(text, opts = {}) {
  return new Paragraph({
    spacing: { after: 120 },
    children: [new TextRun({ text, ...opts })],
  });
}
function bullet(text, level = 0) {
  return new Paragraph({
    numbering: { reference: "bullets", level },
    spacing: { after: 60 },
    children: typeof text === "string" ? [new TextRun(text)] : text,
  });
}
function cell(content, { headerCell = false, fill = null, w = null, bold = false } = {}) {
  const runs = Array.isArray(content) ? content : [new TextRun({ text: String(content), bold: bold || headerCell, color: headerCell ? "FFFFFF" : "000000" })];
  return new TableCell({
    borders,
    width: w ? { size: w, type: WidthType.DXA } : undefined,
    shading: { fill: headerCell ? HEAD_FILL : (fill || "FFFFFF"), type: ShadingType.CLEAR },
    margins: { top: 80, bottom: 80, left: 120, right: 120 },
    children: [new Paragraph({ children: runs })],
  });
}
function table(headers, rows, colWidths) {
  const headRow = new TableRow({
    tableHeader: true,
    children: headers.map((htext, i) => cell(htext, { headerCell: true, w: colWidths[i] })),
  });
  const bodyRows = rows.map((r, ri) =>
    new TableRow({
      children: r.map((c, i) => cell(c, { w: colWidths[i], fill: ri % 2 ? ALT_FILL : "FFFFFF" })),
    })
  );
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA },
    columnWidths: colWidths,
    rows: [headRow, ...bodyRows],
  });
}

const doc = new Document({
  styles: {
    default: { document: { run: { font: "Arial", size: 21 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 30, bold: true, font: "Arial", color: "1F3B57" },
        paragraph: { spacing: { before: 280, after: 160 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 25, bold: true, font: "Arial", color: "2C5F8A" },
        paragraph: { spacing: { before: 200, after: 100 }, outlineLevel: 1 } },
    ],
  },
  numbering: {
    config: [
      { reference: "bullets", levels: [
        { level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 460, hanging: 260 } } } },
        { level: 1, format: LevelFormat.BULLET, text: "–", alignment: AlignmentType.LEFT,
          style: { paragraph: { indent: { left: 920, hanging: 260 } } } },
      ]},
    ],
  },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({
      alignment: AlignmentType.RIGHT,
      border: { bottom: { style: BorderStyle.SINGLE, size: 4, color: "2C5F8A", space: 4 } },
      children: [new TextRun({ text: "HOA Simplified — DataHub Rationale", color: "8A97A4", size: 16 })],
    })] }) },
    footers: { default: new Footer({ children: [new Paragraph({
      alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: "Page ", size: 16, color: "8A97A4" }),
                 new TextRun({ children: [PageNumber.CURRENT], size: 16, color: "8A97A4" })],
    })] }) },
    children: [
      new Paragraph({ spacing: { after: 60 }, children: [new TextRun({ text: "HOA Simplified — DataHub", bold: true, size: 44, color: "1F3B57" })] }),
      new Paragraph({ spacing: { after: 40 }, children: [new TextRun({ text: "Schema Design & Data-Cleaning Rationale", size: 28, color: "2C5F8A" })] }),
      new Paragraph({ spacing: { after: 240 }, children: [new TextRun({ text: "Summit Ridge Community Management case study · Tasks 1–3 · June 2026", italics: true, color: "8A97A4", size: 19 })] }),

      h1("1. Overview"),
      p("This document explains the design decisions behind the HOA Simplified DataHub: a normalized Supabase (Postgres) database that consolidates three messy CSV exports, and the AI-assisted one-pager generator built on top of it. It covers the schema (Task 1), the ingestion and cleaning approach (Task 2), and how the live one-pager is produced (Task 3), then closes with a transparency note on AI-tool usage."),
      p("Stack: Python for the ETL and generator, Supabase/Postgres for storage, an open-source LLM (Llama-3.3-70B-Instruct via the Hugging Face Inference API) for the written summary, and a Gradio web app deployed to Hugging Face Spaces for a shareable URL.", ),

      h1("2. Schema Design (Task 1)"),
      p("The domain has three core entities — associations, board members, and vendors — plus the relationship between associations and vendors. The schema is normalized to third normal form, with a junction table for the many-to-many vendor relationship and a dedicated audit table for data-quality issues."),
      h2("2.1 Tables"),
      table(
        ["Table", "Purpose", "Key columns"],
        [
          ["associations", "One row per HOA (master list)", "id (PK), hoa_code (unique natural key)"],
          ["board_members", "Board roster per association", "id (PK), association_id (FK)"],
          ["vendors", "One row per real company (post-dedup)", "id (PK), status (active/prospect)"],
          ["association_vendors", "Many-to-many junction", "(association_id, vendor_id) composite PK"],
          ["data_quality_flags", "Audit of issues flagged, not silently fixed", "entity_type, entity_key, issue"],
          ["v_association_one_pager", "View: HOA + board + vendors + flags as JSON", "read by the generator in one query"],
        ],
        [2400, 4360, 2600]
      ),
      h2("2.2 Key decisions and rationale"),
      bullet([new TextRun({ text: "Surrogate keys + natural key. ", bold: true }), new TextRun("Every table has a generated bigint id, but associations also keep hoa_code as a UNIQUE business key, since the source files and vendor cells reference associations by that code.")]),
      bullet([new TextRun({ text: "Correct types, never text for money or dates. ", bold: true }), new TextRun("monthly_dues and reserve_balance are numeric; dates are date; fiscal year end is a smallint month (1–12) with a CHECK constraint; reserve-study precision is recorded so month-only dates are not mistaken for exact ones.")]),
      bullet([new TextRun({ text: "Many-to-many done properly. ", bold: true }), new TextRun("A vendor can serve many associations and an association can use many vendors, so the link lives in association_vendors. A prospect (serves no one yet) is simply a vendor with zero junction rows and status = 'prospect' — no nulls or sentinel rows needed.")]),
      bullet([new TextRun({ text: "Referential integrity. ", bold: true }), new TextRun("Foreign keys cascade on delete; enumerated fields (board role, vendor status, reserve precision) are guarded by CHECK constraints; a unique constraint on (association_id, full_name, role, term_start) structurally prevents the duplicated board row from re-entering.")]),
      bullet([new TextRun({ text: "Auditability built in. ", bold: true }), new TextRun("data_quality_flags records every ambiguous or lossy decision, so cleaning is transparent rather than hidden inside the ETL.")]),

      new Paragraph({ children: [new PageBreak()] }),
      h1("3. Data Ingestion & Cleaning (Task 2)"),
      p("All three CSVs are loaded by a Python ETL (etl/) that cleans values, de-duplicates vendors, and records flags. The load is a single transaction that truncates and reloads the data tables — the simplest way to guarantee idempotency for a one-shot client export (re-running yields identical state)."),
      h2("3.1 Field-level cleaning rules"),
      table(
        ["Field", "Raw examples", "Rule applied"],
        [
          ["Currency", "$285.00, 310, $0, 61,200", "Strip $ and commas → numeric. $0 kept but flagged."],
          ["Reserve balance", "N/A, TBD, blank", "→ NULL, and flagged (reserve_na / reserve_tbd)."],
          ["Dates", "2023-04-12, 01/01/2025, 04/2022, March 2024", "Multi-format parse. Month-only → first of month + precision flag."],
          ["State", "CA, Calif., California", "Normalized to CA."],
          ["Fiscal year end", "December, 12, blank", "→ month integer 1–12 (NULL if blank)."],
          ["Unit count", "blank", "→ NULL, flagged (missing_unit_count)."],
          ["has_reserve_study", "Yes, yes, No", "→ boolean; cross-checked against the study date."],
          ["Board term end", "blank", "→ NULL, treated as an open/current term."],
          ["Emails", "blank, mixed case", "Lower-cased; blank → NULL and flagged."],
        ],
        [1900, 3360, 4100]
      ),
      h2("3.2 Vendor de-duplication"),
      p("Vendors arrive duplicated with spelling, suffix, and phone-format variants, each row possibly serving different associations. A union-find groups rows that share any of: normalized email, phone digits, or a suffix-stripped name (dropping LLC / Inc. / Co. / Services). Each group collapses to one canonical vendor, the served-HOA codes and service areas are unioned, and COI is true if any source row said yes. 14 raw rows became 10 canonical vendors:"),
      table(
        ["Canonical vendor", "Variants merged", "Associations served"],
        [
          ["Bright Path Landscaping", "3 (incl. “… LLC”)", "SR-01, SR-04, SR-07, SR-10"],
          ["Coastline Plumbing", "2 (phone formatted 3 ways)", "SR-04, SR-07, SR-10"],
          ["Reliable Electrical Services", "2 (“Reliable Electric”)", "SR-01"],
        ],
        [3000, 3160, 3200]
      ),
      h2("3.3 Prospects"),
      p("Four vendors serve no association yet — Evergreen Tree Care, Summit Roofing Co., GreenLeaf Pest Control, and ClearView Window Cleaning. They are loaded with status = 'prospect' and zero junction rows, so they are retained for future use without polluting any association's vendor list."),
      h2("3.4 Flagged, not silently fixed"),
      p("45 data-quality flags were recorded during the load. The intent is that a human can review anything ambiguous rather than trust an invisible auto-fix:"),
      table(
        ["Flag", "Count", "Meaning"],
        [
          ["open_term", "19", "Board term_end blank → treated as current"],
          ["missing_email", "8", "Board member has no email"],
          ["prospect", "4", "Vendor serves no association yet"],
          ["missing_board_email", "3", "Association has no board email"],
          ["merged_duplicates", "3", "Vendor variants merged into one"],
          ["missing_unit_count", "2", "Unit count absent"],
          ["reserve_na", "2", "Reserve balance was N/A"],
          ["study_date_month_only", "2", "Only month/year known for study date"],
          ["duplicate_row", "1", "Exact duplicate board row dropped"],
          ["reserve_tbd", "1", "Reserve balance was TBD"],
        ],
        [3000, 1200, 5160]
      ),

      new Paragraph({ children: [new PageBreak()] }),
      h1("4. One-Pager Generator (Task 3)"),
      p("The generator reads live from Supabase (never the CSVs or hardcoded values) and regenerates whenever the underlying data changes. For a chosen association it queries the v_association_one_pager view, then renders a styled one-page HTML profile with five sections: identity, financial snapshot, governance (board roster, current vs. expired terms), vendors (count by trade plus a list through the junction), and an LLM-written “Summary / areas to watch.”"),
      h2("4.1 How the AI summary stays trustworthy"),
      bullet([new TextRun({ text: "Deterministic findings first. ", bold: true }), new TextRun("Rule-based checks (no reserve study, low reserve-per-unit, incomplete board, expired terms, missing COI) are computed in code and always run — even with no network or API key.")]),
      bullet([new TextRun({ text: "LLM writes prose, not facts. ", bold: true }), new TextRun("Those structured findings are passed to Llama-3.3-70B with an instruction to use only the given facts and invent no numbers; its job is wording, leading with the most material risk.")]),
      bullet([new TextRun({ text: "Graceful degradation. ", bold: true }), new TextRun("If the LLM is unavailable, the generator falls back to a deterministic prose rendering of the same findings, so it never hard-fails.")]),
      bullet([new TextRun({ text: "Missing data is explicit. ", bold: true }), new TextRun("Gaps render as clear text such as “Reserve study: not on file” rather than blanks.")]),
      h2("4.2 Delivery"),
      p("The generator runs as a CLI (python -m generator.generate SR-04) and as a Gradio web app deployed to a private Hugging Face Space, giving a shareable URL where a reviewer can pick any association and see its live one-pager. PDF export is available via the CLI's --pdf flag on machines with the Pango library installed."),

      h1("5. How AI Tools Were Used"),
      p("AI tools were used throughout, as encouraged. In the spirit of transparency:"),
      bullet("Claude (Anthropic) acted as a pair-programmer: drafting the schema, the Python ETL and parsers, the Gradio app, and this document, and driving the Supabase load and Hugging Face deployment."),
      bullet("Llama-3.3-70B-Instruct (open-source, via Hugging Face) is the runtime model that writes each one-pager's summary paragraph."),
      bullet([new TextRun({ text: "Human review and overrides: ", bold: true }), new TextRun("the vendor-matching strategy (union-find over email/phone/name) was chosen and verified against the actual merge cases; the decision to flag rather than auto-fix $0/TBD reserves and month-only dates was deliberate; LLM output is constrained to pre-computed facts to prevent hallucinated figures; and a deterministic fallback was added so the product never depends solely on the model.")]),

      h1("6. Deliverables"),
      table(
        ["Item", "Where"],
        [
          ["Supabase DataHub", "Schema + cleaned data + view, in the Supabase project"],
          ["One-pager web app", "Private Hugging Face Space (Gradio) — live URL"],
          ["Generator + ETL code", "etl/ and generator/ (CLI: python -m generator.generate)"],
          ["Example one-pagers", "out/SR-04.html, out/SR-06.html, out/SR-10.html"],
          ["This rationale", "docs/rationale.docx"],
        ],
        [3000, 6360]
      ),
    ],
  }],
});

Packer.toBuffer(doc).then((buf) => {
  fs.writeFileSync("docs/rationale.docx", buf);
  console.log("Wrote docs/rationale.docx", buf.length, "bytes");
});
