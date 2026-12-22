import { useState } from "react";
import { FileUp, RotateCcw } from "lucide-react";
import { profileBlocked, timestamp, quantity, title, useHousehold } from "./api";
import type { Claim } from "./contracts";
import { Choice, Confirmation, Facts, Modal, Note, PageList, Panel, Pill, Row } from "./ui";

type Stage = {
  import_id: string;
  format: string;
  columns: string[];
  rows: number;
  preview: Record<string, string>[];
  mapping: Record<string, string>;
};
type Preview = {
  rows: number;
  duplicates: number;
  recognized: number;
  unrecognized: number;
  preview: Claim[];
};
const fields: Record<string, string> = {
  broker: "Broker name",
  status: "Status",
  url: "Listing URL",
  date: "Date",
  verification: "Verification",
};
function claimFacts(c: Claim): [string, string][] {
  return [
    ...Object.entries(fields).map(([key, label]): [string, string] => [
      label,
      c[key as keyof Claim]?.toString() || "—",
    ]),
    ["Reconciliation", c.broker_id || "Unrecognized"],
    ["Confidence", String(c.confidence)],
  ];
}
function ImportFile({ close }: { close: () => void }) {
  const { data, change, busy } = useHousehold();
  const [stage, setStage] = useState<Stage>();
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<Preview>();
  const payload = { profile_id: data.profile.id, import_id: stage?.import_id, mapping };
  return (
    <Modal title="Import a report" subtitle={"Assign to " + data.profile.name} onClose={close}>
      <Note warning={data.demo}>
        {data.demo
          ? "Use synthetic reports only. Demo records are shared."
          : "Use your own report only."}{" "}
        Remove unnecessary identifiers before upload. Staged rows are retained locally until
        rollback or expiry.
      </Note>
      {!stage ? (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            const form = new FormData(e.currentTarget);
            form.append("profile_id", data.profile.id);
            const result = await change<Stage>("import/stage", form);
            if (result) {
              setMapping(result.mapping);
              setStage(result);
            }
          }}
        >
          <label>
            Choose a report (UTF-8 CSV or JSON, up to 4 MiB)
            <input type="file" required name="file" accept=".csv,.json,text/csv,application/json" />
          </label>
          <p>
            Use a sanitized structured export. Documents and attachments cannot be opened in this
            browser.
          </p>
          <button className="primary" disabled={busy}>
            Inspect file
          </button>
        </form>
      ) : !preview ? (
        <form
          className="stack"
          onSubmit={async (e) => {
            e.preventDefault();
            setPreview(await change<Preview>("import/preview", payload, { refresh: false }));
          }}
        >
          <h3>
            {stage.format.toUpperCase()} · {quantity(stage.rows, "row")}
          </h3>
          {Object.entries(fields).map(([key, label]) => (
            <label key={key}>
              {label}
              {key === "broker" ? " (required)" : ""}
              <Choice
                required={key === "broker"}
                value={mapping[key] || ""}
                onChange={(e) => setMapping({ ...mapping, [key]: e.target.value })}
              >
                <option value="">{key === "broker" ? "Choose a column" : "Skip this field"}</option>
                {stage.columns.map((col) => (
                  <option key={col} value={col}>
                    {col}
                  </option>
                ))}
              </Choice>
            </label>
          ))}
          <details>
            <summary>Sample rows</summary>
            {stage.preview.map((row, i) => (
              <Facts key={i} items={Object.entries(row)} />
            ))}
          </details>
          <button className="primary" disabled={busy}>
            Preview reconciliation
          </button>
        </form>
      ) : (
        <>
          <Facts
            items={[
              ["Rows", preview.rows],
              ["Duplicates", preview.duplicates],
              ["Recognized", preview.recognized],
              ["Unrecognized", preview.unrecognized],
            ]}
          />
          {preview.preview.map((row, i) => (
            <details key={i}>
              <summary>{row.broker}</summary>
              <Facts items={claimFacts(row)} />
            </details>
          ))}
          <Note>
            Imported records remain third-party claims. They never confirm identity, authorize
            requests or count as verified removals.
          </Note>
          <div className="buttons">
            <button disabled={busy} onClick={() => setPreview(undefined)}>
              Edit mapping
            </button>
            <button
              className="primary"
              disabled={busy}
              onClick={async () => {
                if (
                  await change("import/commit", payload, {
                    success: "Report imported. See Reports for comparison.",
                  })
                )
                  close();
              }}
            >
              Import report
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}

export function Imports() {
  const { data, change, busy } = useHousehold();
  const [upload, setUpload] = useState(false);
  const [rollback, setRollback] = useState("");
  const [source, setSource] = useState<{
    source: Record<string, string>;
    mapping: Record<string, string>;
  }>();
  return (
    <Panel
      title="Report imports"
      action={
        <button onClick={() => setUpload(true)} disabled={busy || profileBlocked(data)}>
          <FileUp size={17} />
          Import report
        </button>
      }
    >
      <p>
        Compare a report from another service with local findings in Reports. Rollback removes the
        imported records while retaining a history entry.
      </p>
      {profileBlocked(data) && (
        <Note warning>Enable profile consent and resume processing before importing.</Note>
      )}
      <PageList
        items={data.imports.history}
        empty="No reports imported."
        render={(batch) => (
          <Row
            key={batch.id}
            title={batch.format.toUpperCase() + " · " + batch.rows + " rows"}
            detail={timestamp(batch.at) + " · " + batch.duplicates + " duplicates"}
            end={
              <span className="tags">
                <Pill status={batch.status} />
                {batch.status === "committed" && (
                  <button
                    className="mini"
                    disabled={busy}
                    onClick={async () =>
                      setSource(
                        await change<{
                          source: Record<string, string>;
                          mapping: Record<string, string>;
                        }>(
                          "import/provenance",
                          { profile_id: data.profile.id, import_id: batch.id },
                          { refresh: false },
                        ),
                      )
                    }
                  >
                    Source
                  </button>
                )}
                {batch.status !== "rolled_back" && (
                  <button type="button" disabled={busy} onClick={() => setRollback(batch.id)}>
                    <RotateCcw size={14} />
                    Rollback
                  </button>
                )}
              </span>
            }
          />
        )}
      />
      {source && (
        <Modal title="Import source" onClose={() => setSource(undefined)}>
          <Facts items={Object.entries(source.source).map(([k, v]) => [title(k), String(v)])} />
          <h3>Column mapping</h3>
          <Facts items={Object.entries(source.mapping).map(([k, v]) => [title(k), v])} />
        </Modal>
      )}
      {upload && <ImportFile close={() => setUpload(false)} />}
      {rollback && (
        <Confirmation
          title="Roll back this import?"
          button="Roll back"
          destructive
          onCancel={() => setRollback("")}
          onConfirm={async () => {
            if (
              await change(
                "import/rollback",
                { profile_id: data.profile.id, import_id: rollback },
                { success: "Import rolled back." },
              )
            )
              setRollback("");
          }}
        >
          <p>
            This removes all records in the selected batch for {data.profile.name}. Your local
            findings are unchanged.
          </p>
        </Confirmation>
      )}
    </Panel>
  );
}
function ClaimDetails({ claim, close }: { claim: Claim; close: () => void }) {
  const { data, change, busy } = useHousehold();
  const [image, setImage] = useState("");
  return (
    <Modal title="Imported claim" onClose={close}>
      <Facts items={claimFacts(claim)} />
      {claim.verification_gap && (
        <Note warning>
          No corresponding independent verification on the same URL and date or later.
        </Note>
      )}
      {claim.has_screenshot && !image && (
        <button
          disabled={busy}
          onClick={async () => {
            const result = await change<{ data: string; mime: string }>(
              "import/evidence",
              { profile_id: data.profile.id, import_id: claim.import_id, row: claim.row },
              { refresh: false },
            );
            if (result?.mime === "image/png") setImage("data:image/png;base64," + result.data);
          }}
        >
          View imported screenshot
        </button>
      )}
      {image && <img className="evidence" src={image} alt="Imported listing evidence" />}
    </Modal>
  );
}
const comparisonNames: Record<string, string> = {
  reported: "Brokers reported",
  recognized: "Recognized",
  missing: "Missing from catalog",
  unique: "Unique to Family Privacy",
  exposed: "Reported exposed",
  removed: "Reported removed",
  new_exposures: "New local exposures",
  conflicts: "Conflicting results",
  verification_gaps: "Verification gaps",
};
export function Comparison() {
  const { data, brokerName } = useHousehold();
  const [claim, setClaim] = useState<Claim>();
  const imports = data.imports;
  return (
    <Panel title="Report comparison">
      <p>Imported claims are separate from verified household observations.</p>
      {imports.history.some((b) => b.status === "committed") ? (
        <>
          <Facts
            items={Object.entries(imports.comparison).map(([k, v]) => [
              comparisonNames[k] || title(k),
              v,
            ])}
          />
          {imports.gaps.length > 0 && (
            <details>
              <summary>Migration gaps</summary>
              {imports.gaps.map((s, i) => (
                <p key={i}>{s}</p>
              ))}
            </details>
          )}
          {!!imports.conflict_ids?.length && (
            <details>
              <summary>Conflicting brokers</summary>
              {imports.conflict_ids.map((id) => (
                <p key={id}>{brokerName(id)}</p>
              ))}
            </details>
          )}
          {!!imports.new_exposure_ids?.length && (
            <details>
              <summary>New local exposures</summary>
              {imports.new_exposure_ids.map((id) => (
                <p key={id}>{brokerName(id)}</p>
              ))}
            </details>
          )}
          <h3>Imported claims</h3>
          <PageList
            items={imports.claims}
            render={(c) => (
              <Row
                key={c.import_id + "-" + c.row}
                title={c.broker}
                detail={[c.status, c.date, c.verification].filter(Boolean).join(" · ")}
                onClick={() => setClaim(c)}
              />
            )}
          />
          {claim && <ClaimDetails claim={claim} close={() => setClaim(undefined)} />}
        </>
      ) : (
        <p>Import a report below to start a comparison.</p>
      )}
    </Panel>
  );
}
