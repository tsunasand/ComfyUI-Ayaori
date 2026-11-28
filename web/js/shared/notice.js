// backend の通知（shared/notice.py の send_notice）を ComfyUI の toast で出す共通の部品。
// status欄を持たないノード（Ayaori Universal Loader）が、止めずに気づかせるため。
// ComfyUIのappをimportしない（api と toast は呼出し側が渡す）。toast が無い環境では何もしない。

export const NOTICE_EVENT = "ayaori.notice";

export function installNotice({ api, toast } = {}) {
    if (!api || typeof api.addEventListener !== "function") return;
    api.addEventListener(NOTICE_EVENT, (event) => {
        const detail = event?.detail || {};
        if (!toast || typeof toast.add !== "function") return;
        try {
            toast.add({ severity: detail.severity || "warn", summary: String(detail.summary || "Ayaori"),
                        detail: String(detail.detail || ""), life: 8000 });
        } catch (error) {
            console.warn("[Ayaori] notice failed", error);
        }
    });
}
