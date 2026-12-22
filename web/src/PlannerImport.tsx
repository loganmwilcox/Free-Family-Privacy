import { useEffect, useRef, useState } from "react";
import { request, useHousehold } from "./api";
import type { Broker } from "./contracts";
import { Modal, Note } from "./ui";

type Catalog = {
  services: { id: string; product: string; email: string }[];
  template: string;
  snapshot: string;
};
type Preview = { broker: Broker; recipient: string; text: string; snapshot: string };

// The encrypted draft contains three strings. It cannot specify a recipient,
// effect, template, approval, network request or cryptographic work factor.
async function readDraft(file: File, password: string) {
  if (file.size < 45 || file.size > 4096) throw Error();
  const bytes = new Uint8Array(await file.arrayBuffer());
  const encoder = new TextEncoder();
  const material = await crypto.subtle.importKey("raw", encoder.encode(password), "PBKDF2", false, [
    "deriveKey",
  ]);
  const key = await crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: bytes.slice(0, 16), iterations: 600000, hash: "SHA-256" },
    material,
    { name: "AES-GCM", length: 256 },
    false,
    ["decrypt"],
  );
  const raw = await crypto.subtle.decrypt(
    {
      name: "AES-GCM",
      iv: bytes.slice(16, 28),
      additionalData: encoder.encode("family-privacy-plan-v1"),
    },
    key,
    bytes.slice(28),
  );
  const draft = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(raw));
  if (
    !draft ||
    typeof draft !== "object" ||
    Object.keys(draft).sort().join(",") !== "email,id,person" ||
    Object.values(draft).some(
      (v) => typeof v !== "string" || !v.trim() || /[\p{Cc}\u202a-\u202e\u2066-\u2069]/u.test(v),
    ) ||
    draft.person.length > 100 ||
    draft.email.length > 160 ||
    !/^[^\s@<>]+@[^\s@<>]+$/.test(draft.email) ||
    !/^[a-z0-9][a-z0-9._-]{0,127}\.m-[a-f0-9]{20}$/.test(draft.id)
  )
    throw Error();
  return draft as { id: string; person: string; email: string };
}

export function PlannerImport({
  close,
  select,
}: {
  close: () => void;
  select: (broker: Broker) => void;
}) {
  const { data, brokerById } = useHousehold();
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState("");
  const [reading, setReading] = useState(false);
  const generation = useRef(0);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    const clear = () => {
      generation.current++;
      form.current?.reset();
      setPreview(undefined);
      setReading(false);
    };
    window.addEventListener("pagehide", clear);
    return () => {
      generation.current++;
      window.removeEventListener("pagehide", clear);
    };
  }, []);
  async function open(file: File, password: string) {
    const current = ++generation.current;
    setError("");
    setReading(true);
    try {
      const draft = await readDraft(file, password);
      if (current !== generation.current) return;
      const catalog = await request<Catalog>(
        "planner?profile_id=" + encodeURIComponent(data.profile.id),
      );
      if (current !== generation.current) return;
      const matches = catalog.services.filter((row) => row.id === draft.id);
      const broker = brokerById.get(draft.id.slice(0, draft.id.lastIndexOf(".")));
      if (!broker || matches.length !== 1 || data.paused_brokers.includes(broker.id)) {
        setError("This service or contact is unavailable. Review the current broker directory.");
        return;
      }
      const fields: Record<string, string> = {
        product: matches[0].product,
        person: draft.person,
        email: draft.email,
      };
      const text = catalog.template.replace(/\{\{(product|person|email)\}\}/g, (_, k) => fields[k]);
      setPreview({ broker, recipient: matches[0].email, text, snapshot: catalog.snapshot });
    } catch {
      if (current === generation.current)
        setError("Could not open the draft. Check the file, passphrase and secure connection.");
    } finally {
      if (current === generation.current) setReading(false);
    }
  }
  return (
    <Modal title="Open offline plan" subtitle="Private preview" onClose={close}>
      {preview ? (
        <>
          <h3>{preview.broker.name}</h3>
          <p className="browser-url">Current catalog contact · {preview.recipient}</p>
          <small>Catalog date · {preview.snapshot}. Verify the address independently.</small>
          <pre className="source">{preview.text}</pre>
          <Note>
            The next step opens the service record and clears this draft. No profile details,
            approvals or requests will be imported.
          </Note>
          <div className="buttons">
            <button className="primary" onClick={() => select(preview.broker)}>
              Open broker record
            </button>
            <button onClick={close}>Discard preview</button>
          </div>
        </>
      ) : (
        <form
          ref={form}
          className="stack"
          autoComplete="off"
          onSubmit={(e) => {
            e.preventDefault();
            const values = new FormData(e.currentTarget);
            e.currentTarget.reset();
            const file = values.get("file");
            if (file instanceof File) void open(file, String(values.get("password")));
          }}
        >
          <p>
            Choose a draft from the standalone planner. Your browser decrypts it locally and
            rebuilds the letter using the current catalog. The file and passphrase stay in this tab.
          </p>
          <label>
            Encrypted plan (.fpplan)
            <input type="file" name="file" accept=".fpplan" required disabled={reading} />
          </label>
          <label>
            Plan passphrase
            <input
              type="password"
              name="password"
              required
              minLength={14}
              maxLength={256}
              autoComplete="off"
              disabled={reading}
            />
          </label>
          {error && <p role="alert">{error}</p>}
          <button className="primary" disabled={reading}>
            {reading ? "Opening…" : "Preview draft"}
          </button>
        </form>
      )}
    </Modal>
  );
}
