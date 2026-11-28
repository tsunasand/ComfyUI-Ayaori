// Ayaori Image Saverのhelpウインドウ（selector_help_window.js と同じ作り）。
//
// Repositoryの guides/saver_help.md を backend（GET /ayaori/saver_help、応答 {status: "ok", markdown}）
// から読み、表示言語の節（`## English` 等）だけを Markdown として出す。help表示の失敗はノードの動きと
// 無関係（HTTPとウインドウだけの経路）。
//
// 表示はすべて ui/window の部品で組み立て、文字列は textContent か Markdown の木として
// 入れる。HTML文字列を使わない。

import { app } from "../../../../scripts/app.js";
import { api } from "../../../../scripts/api.js";
import { createWindow } from "../ui/window/panel.js";
import { el } from "../ui/window/dom.js";
import { renderMarkdown, extractLanguageSection } from "../ui/window/markdown.js";

const DICTIONARY = {
    en: {
        title: "Ayaori Image Saver Help",
        target: "Target",
        noTarget: "(no target)",
        language: "Language",
        close: "Close",
        reload: "Reload",
        loading: "Loading…",
        errorKind: "Cause: {kind}",
        consoleHint: "See the ComfyUI console for details.",
        fetchError: "The help could not be loaded from the server.",
        plainNotice: "Shown as plain text because the Markdown could not be displayed.",
    },
    ja: {
        title: "Ayaori Image Saver ヘルプ",
        target: "対象",
        noTarget: "（対象なし）",
        language: "言語",
        close: "閉じる",
        reload: "再読込",
        loading: "読み込み中…",
        errorKind: "原因: {kind}",
        consoleHint: "詳細はComfyUIのconsoleを確認してください。",
        fetchError: "サーバーからヘルプを読み込めませんでした。",
        plainNotice: "Markdownを表示できなかったため、plain textで表示しています。",
    },
    "zh-CN": {
        title: "Ayaori Image Saver 帮助",
        target: "对象",
        noTarget: "（无对象）",
        language: "语言",
        close: "关闭",
        reload: "重新加载",
        loading: "加载中…",
        errorKind: "原因: {kind}",
        consoleHint: "详情请查看ComfyUI控制台。",
        fetchError: "无法从服务器加载帮助。",
        plainNotice: "无法显示Markdown，已以纯文本显示。",
    },
    "zh-TW": {
        title: "Ayaori Image Saver 說明",
        target: "對象",
        noTarget: "（無對象）",
        language: "語言",
        close: "關閉",
        reload: "重新載入",
        loading: "載入中…",
        errorKind: "原因: {kind}",
        consoleHint: "詳情請查看ComfyUI主控台。",
        fetchError: "無法從伺服器載入說明。",
        plainNotice: "無法顯示Markdown，已以純文字顯示。",
    },
};

const STYLE_ID = "ayaori-saver-help-style";
const STYLE = `
.ayaori-sh-bar { display: flex; gap: 4px; margin-bottom: 8px; justify-content: flex-end; }
.ayaori-sh-content h1, .ayaori-sh-content h2, .ayaori-sh-content h3 { margin: .6em 0 .3em; }
.ayaori-sh-content h1 { font-size: 1.3em; } .ayaori-sh-content h2 { font-size: 1.15em; }
.ayaori-sh-content h3 { font-size: 1.05em; }
.ayaori-sh-content p, .ayaori-sh-content ul, .ayaori-sh-content ol { margin: .3em 0; }
.ayaori-sh-content pre { background: rgba(0,0,0,.3); padding: 6px 8px; border-radius: 4px;
  white-space: pre-wrap; word-break: break-word; }
.ayaori-sh-content code { background: rgba(0,0,0,.25); padding: 0 3px; border-radius: 3px; }
.ayaori-sh-content pre code { background: none; padding: 0; }
.ayaori-sh-content table { border-collapse: collapse; } .ayaori-sh-content th,
.ayaori-sh-content td { border: 1px solid var(--border-color, #555); padding: 2px 6px; }
.ayaori-sh-content blockquote { border-left: 3px solid var(--border-color, #555); margin: .3em 0;
  padding-left: 8px; opacity: .9; }
`;

let helpWindow = null;
let payload = null;     // 最後に受け取った backend の応答（status が ok のもの）
let loadError = null;   // 取得の失敗（応答の error_kind があれば持つ）
let loading = false;

function ensureStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    document.head.appendChild(style);
}

function comfyLocale() {
    try {
        return app.extensionManager?.setting?.get?.("Comfy.Locale")
            ?? app.ui?.settings?.getSettingValue?.("Comfy.Locale") ?? null;
    } catch (_) {
        return null;
    }
}

async function loadPayload() {
    loading = true;
    loadError = null;
    helpWindow?.redraw();
    try {
        const response = await api.fetchApi("/ayaori/saver_help");
        const data = await response.json().catch(() => null);
        if (!response.ok || !data || data.status !== "ok" || typeof data.markdown !== "string") {
            console.warn("[Ayaori] saver help request failed", response.status, data && data.error_kind);
            payload = null;
            loadError = { kind: data?.error_kind || null };
        } else {
            payload = data;
        }
    } catch (error) {
        console.warn("[Ayaori] saver help request failed", error);
        payload = null;
        loadError = { kind: null };
    } finally {
        loading = false;
        helpWindow?.redraw();
    }
}

function render(body, { doc, language, t }) {
    const reload = el(doc, "button", { text: t("reload") });
    reload.addEventListener("click", () => loadPayload());
    body.appendChild(el(doc, "div", { className: "ayaori-sh-bar", children: [reload] }));

    const content = el(doc, "div", { className: "ayaori-sh-content" });
    body.appendChild(content);
    if (loading && !payload) {
        content.appendChild(el(doc, "p", { text: t("loading") }));
        return;
    }
    if (loadError || !payload) {
        content.appendChild(el(doc, "p", { className: "ayaori-window-error", text: t("fetchError") }));
        if (loadError?.kind) content.appendChild(el(doc, "p", { text: t("errorKind", { kind: loadError.kind }) }));
        content.appendChild(el(doc, "p", { text: t("consoleHint") }));
        return;
    }
    try {
        const { mode, node } = renderMarkdown(extractLanguageSection(payload.markdown, language), doc);
        if (mode === "plain") content.appendChild(el(doc, "div", { className: "ayaori-window-notice", text: t("plainNotice") }));
        content.appendChild(node);
    } catch (error) {
        // 表示の失敗はhelpの中だけに留める
        console.warn("[Ayaori] saver help display failed", error);
        content.appendChild(el(doc, "p", { className: "ayaori-window-error", text: t("fetchError") }));
    }
}

// ノードの Help ボタン（saver_node.js）から開く。openOptions は外枠（ui/window/panel.js）の open へそのまま渡す
// （Saverには設定ウインドウが無いので、今は使わない）
export function openSaverHelp(node, openOptions = {}) {
    ensureStyle();
    if (!helpWindow) {
        helpWindow = createWindow({
            nodeType: "AyaoriImageSaver",
            displayName: "Ayaori Image Saver",
            dictionary: DICTIONARY,
            titleKey: "title",
            getGraph: () => app.graph,
            getCanvas: () => app.canvas,
            getComfyLocale: comfyLocale,
            render,
            // 右下のつまみで大きさを変えられる
            resizable: true,
        });
    }
    helpWindow.open(node, openOptions);
    loadPayload();
}
