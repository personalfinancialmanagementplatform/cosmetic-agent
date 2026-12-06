/** Sequential, explicitly retried writes through the existing skin-record API. */
export type SkinRecordInput = {
  recordDate: string; region: string; conditions: string[]; severity: number;
  notes?: string; sessionId?: string; userId?: string; requestId?: string;
};
export type SkinSaveProgress = {
  region: string; state: "pending" | "saving" | "saved" | "unconfirmed"; recordId?: string;
};
export class SkinSaveUnsupportedError extends Error {
  constructor() { super("儲存服務尚未完成更新，這次尚未送出新紀錄。請稍後再試。"); }
}
export class SkinSaveJournalError extends Error {
  constructor() { super("無法保留重送編號，尚未送出新紀錄。請允許此網站使用分頁儲存空間後再試。"); }
}
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
export function createSkinRecordBatchSaver(deps: {
  checkSupport: (owner: string) => Promise<void>;
  storage: () => Pick<Storage, "getItem" | "setItem">;
  digest: (value: string) => Promise<string>;
  uuid: () => string;
  send: (input: SkinRecordInput) => Promise<Record<string, unknown>>;
}) {
  let busy = false;
  const confirmed = new Map<string, string>();
  const uncertain = new Set<string>();
  return {
    async save(owner: string, session: string, inputs: SkinRecordInput[],
      changed: (progress: SkinSaveProgress[]) => void): Promise<boolean | null> {
      if (busy) return null;
      busy = true;
      // Snapshot before any await: edits cannot change an in-flight batch.
      const snapshot = inputs.map(input => ({ ...input, conditions: [...input.conditions] }));
      const progress: SkinSaveProgress[] = snapshot.map(input => ({region: input.region, state: "pending"}));
      const emit = () => changed(progress.map(item => ({...item})));
      try {
        emit();
        const prepared: {key: string; requestId: string}[] = [];
        // Persist every opaque request key BEFORE sending anything. No health text is stored.
        for (const [index, input] of snapshot.entries()) {
          const fingerprint = await deps.digest(JSON.stringify([
            input.recordDate, input.region, input.conditions, input.severity, input.notes || "",
          ]));
          const key = `blink:skin-save:${owner}:${session}:${fingerprint}`;
          const known = confirmed.get(key);
          if (known) {
            progress[index] = {region: input.region, state: "saved", recordId: known};
            emit();
          } else if (uncertain.has(key)) {
            progress[index].state = "unconfirmed";
            emit();
          }
          try {
            const storage = deps.storage();
            const previous = storage.getItem(key);
            const requestId = previous ?? deps.uuid();
            if (!UUID.test(requestId)) throw new SkinSaveJournalError();
            storage.setItem(key, requestId);
            if (storage.getItem(key) !== requestId) throw new SkinSaveJournalError();
            prepared.push({key, requestId});
          } catch { throw new SkinSaveJournalError(); }
        }
        // Preserve earlier acknowledgements even if this read fails during a retry.
        // Mixed releases still fail BEFORE any POST, never after a legacy write.
        await deps.checkSupport(owner);
        for (let i = 0; i < snapshot.length; i++) {
          const {key, requestId} = prepared[i];
          const known = confirmed.get(key);
          if (known) {
            progress[i] = {region: snapshot[i].region, state: "saved", recordId: known};
            emit();
            continue;
          }
          uncertain.add(key);
          progress[i].state = "saving";
          emit();
          try {
            const result = await deps.send({...snapshot[i], sessionId: session, userId: owner, requestId});
            // An HTTP 200 without a keyed receipt is not a confirmed save.
            if (result.ok !== true || result.request_id !== requestId ||
                typeof result.record_id !== "string" || !UUID.test(result.record_id)) {
              throw new Error("Missing keyed save receipt");
            }
            confirmed.set(key, result.record_id);
            uncertain.delete(key);
            progress[i] = {region: snapshot[i].region, state: "saved", recordId: result.record_id};
            emit();
          } catch (error) {
            progress[i].state = "unconfirmed";
            emit();
            throw error;
          }
        }
        return true;
      } finally { busy = false; }
    },
  };
}
