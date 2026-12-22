import "./system-flow.css";

/*
 * System Flow documentation: the MID / MR / Sample decision matrix.
 * Documentation only — this component renders static explanatory content
 * and must never be relied on for behaviour.
 */

type Step = {
  decision: string;
  detail?: string;
  yes: string;
  no: string;
  sets: string;
};

const STEPS: Step[] = [
  {
    decision: "Does this lot already exist?",
    detail:
      "Same plant / store / material / supplier / batches / PO / GRN / vehicle = same MID.",
    yes: "Duplicate blocked — open the existing MR, or confirm resampling (step 11).",
    no: "New lot accepted.",
    sets: "On a new lot: MID created · MR sequence 0 · MR status DRAFT · Release BLOCKED · specification locked · workflow event Stage 1.",
  },
  {
    decision: "Is the receipt submitted for sampling?",
    yes: "Sampling can begin.",
    no: "Stays draft; nothing else can move.",
    sets: "MR status PENDING_SAMPLING · Release stays BLOCKED · Stage 2.",
  },
  {
    decision: "Can a sample be created?",
    detail: "Latest MR? No sample marked final in this MID?",
    yes: "Sample created with the next sequence number across the MID.",
    no: "Blocked — samples only on the latest MR; a final-marked MID is closed forever.",
    sets: "Sample status CREATED · type INITIAL first time, RETEST on a resample MR · Final = No · MR SAMPLING_IN_PROGRESS · Stage 3.",
  },
  {
    decision: "Has the sample physically reached testing?",
    detail: "Collected → sent to lab → received → testing, in order.",
    yes: "Result entry opens.",
    no: "Results cannot be entered yet.",
    sets: "Sample COLLECTED → SENT_TO_LAB → RECEIVED_AT_LAB → TESTING · MR SAMPLE_SENT_TO_LAB → LAB_IN_PROGRESS · Stages 4–7.",
  },
  {
    decision: "What does each result say against the specification?",
    yes: "Each attribute independently: PASS inside limits · FAIL outside limits · PENDING not entered.",
    no: "—",
    sets: "Evaluation set per attribute · result status DRAFT · editable only while the sample is TESTING · Stage 8.",
  },
  {
    decision: "Are all mandatory results complete?",
    yes: "Results can be submitted.",
    no: "Submission blocked — the missing mandatory result is named.",
    sets: "Sample RESULTS_SUBMITTED · results SUBMITTED · MR RESULTS_AVAILABLE · Stage 9.",
  },
  {
    decision: "Are the submitted results approved?",
    yes: "Quality review opens; results are locked forever.",
    no: "Stays submitted; no disposition is possible.",
    sets: "Sample RESULTS_APPROVED · results APPROVED · MR UNDER_REVIEW · Stage 10.",
  },
  {
    decision: "Is there any FAIL among approved mandatory results?",
    yes: "Normal acceptance is removed; deviation / conditional / hold / rejection are available and a reason is mandatory.",
    no: "Normal acceptance is available; deviation and rejection are removed — nothing failed.",
    sets: "The disposition menu itself is set by this answer — QA cannot pick an invalid decision.",
  },
  {
    decision: "What disposition does QA record?",
    yes: "Accepted / Deviation / Conditional → material usable · On hold → paused, not terminal · Rejected → material unusable.",
    no: "—",
    sets: "MR status becomes the disposition · disposition record with reason / grade · Stage 11.",
  },
  {
    decision: "Release — set automatically from step 9",
    yes: "Accepted, deviation or conditional → RELEASED · Rejected → REJECTED · On hold → stays BLOCKED.",
    no: "—",
    sets: "Release state is set only here. No other step — including final marking — can release material.",
  },
  {
    decision: "Resample check — every condition must be Yes",
    detail:
      "Initial sample exists · resampling switched on · latest MR · terminal disposition recorded · no final sample · not On Hold.",
    yes: "Loop back: new MR sequence +1 under the same MID, the next sample continues the sequence — return to step 2.",
    no: "No resample; the lot stays at its current decision.",
    sets: "New MR DRAFT · Release BLOCKED · prior decision stays visible until the new sample is tested · resampling_enabled is the master switch.",
  },
  {
    decision: "Mark final?",
    detail: "Latest sample, on the latest MR, results approved.",
    yes: "MID closed forever — no more samples, no more resampling, audit chain frozen.",
    no: "MID stays open; resampling remains possible.",
    sets: "Final = Yes with who and when · MID basis now reads this sample · release state unchanged by this step.",
  },
];

const BASES = [
  {
    title: "MID basis — the lot's final truth",
    text: "Read the sample marked Final = Yes. One lot, counted once, with its closing decision.",
  },
  {
    title: "MR basis — the current receipt",
    text: "Read the latest sample — highest sequence across the MID — with that MR's workflow state, disposition and release state.",
  },
  {
    title: "Sample basis — every attempt",
    text: "Read each sample individually: sequence, type, workflow state, PASS / FAIL and final flag — including failed attempts.",
  },
];

async function downloadEmbeddedPdf(
  load: () => Promise<{ default: string }>,
  filename: string,
) {
  const { default: pdfBase64 } = await load();
  const binary = atob(pdfBase64);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i += 1) {
    bytes[i] = binary.charCodeAt(i);
  }
  const url = URL.createObjectURL(
    new Blob([bytes], { type: "application/pdf" }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadFlowchartPack() {
  return downloadEmbeddedPdf(
    () => import("./system-flow-pdf"),
    "FAIQMS-MID-MR-Sample-Flowcharts-JSW-Steel.pdf",
  );
}

function downloadIllustration() {
  return downloadEmbeddedPdf(
    () => import("./system-flow-illustration-pdf"),
    "FAIQMS-Stages-States-Flags-Illustration.pdf",
  );
}

export default function SystemFlowDocumentation() {
  return (
    <div className="systemFlow">
      <div className="systemFlowHero">
        <span className="systemFlowEyebrow">SYSTEM FLOW · DECISION MATRIX</span>
        <h2>
          Every system flag and status is set by one of twelve business
          decisions — nothing changes silently
        </h2>
        <p>
          Read top to bottom. Each row is a question the system asks, what
          happens on Yes and on No, and exactly what the system sets.{" "}
          <strong>MID</strong> is the lot, <strong>MR</strong> is each receipt
          attempt, and the sample sequence runs across the whole MID — the
          highest number is the latest sample.
        </p>
        <div className="systemFlowChips" aria-label="Key definitions">
          <span className="systemFlowChip">MID — one lot for life</span>
          <span className="systemFlowChip">MR — receipt sequence 0, 1, 2…</span>
          <span className="systemFlowChip">Sample — sequence across the MID</span>
          <span className="systemFlowChip systemFlowChipAccent">
            Release set only at disposition
          </span>
        </div>
        <div className="systemFlowDownloads">
          <div className="systemFlowDownload">
            <div>
              <strong>Flowchart pack — JSW Steel colours</strong>
              <p>
                4 pages: school flowchart, business flowchart, BCG view and
                this decision matrix, as a printable PDF.
              </p>
            </div>
            <button type="button" onClick={downloadFlowchartPack}>
              Download PDF ↓
            </button>
          </div>
          <div className="systemFlowDownload">
            <div>
              <strong>Stages, states &amp; flags illustration</strong>
              <p>
                One-page graphical view: eleven stages, MID / MR / Sample /
                Results swimlanes and every gating flag, as a printable PDF.
              </p>
            </div>
            <button type="button" onClick={downloadIllustration}>
              Download PDF ↓
            </button>
          </div>
        </div>
      </div>

      <div className="systemFlowTableWrap">
        <table className="systemFlowTable">
          <thead>
            <tr>
              <th scope="col">Step</th>
              <th scope="col">Decision the system asks</th>
              <th scope="col">If YES</th>
              <th scope="col">If NO</th>
              <th scope="col">System sets</th>
            </tr>
          </thead>
          <tbody>
            {STEPS.map((step, index) => (
              <tr key={step.decision}>
                <td className="systemFlowStep">{index + 1}</td>
                <td className="systemFlowDecision">
                  <strong>{step.decision}</strong>
                  {step.detail && <span>{step.detail}</span>}
                </td>
                <td className="systemFlowYes">{step.yes}</td>
                <td className="systemFlowNo">{step.no}</td>
                <td className="systemFlowSets">{step.sets}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 className="systemFlowSubhead">How the business reads the outcome</h3>
      <div className="systemFlowBases">
        {BASES.map((basis) => (
          <section key={basis.title} className="systemFlowBasis">
            <h4>{basis.title}</h4>
            <p>{basis.text}</p>
          </section>
        ))}
      </div>

      <div className="systemFlowNote">
        <p>
          Every step writes a workflow event (stages 1–11) against the MR and
          sample, with the actor and before / after values, in the same
          transaction as the change. Sample sequence across the MID is the
          governing rule for “latest sample”; disposition and release state
          live on the MR and are inherited by its samples.
        </p>
      </div>
    </div>
  );
}
