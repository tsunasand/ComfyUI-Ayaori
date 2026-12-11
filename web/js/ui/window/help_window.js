// Helpウインドウの共通の部品（Ayaori Profile Selector、Ayaori Image Saver、Ayaori Prompt Server が使う）。
//
// 同梱の guides/*.md を backend（各ノードの route、応答 {status: "ok", markdown}）から読み、表示言語の節
// （`## English` 等）だけを Markdown として出す。help表示の失敗はノードの動きと無関係（HTTPとウインドウだけの経路）。
// ノードごとに違うのは題、読む route、ノードの種類の名前だけなので、それを受け取って開く関数を作る。
//
// 窓と読込の状態（読み込んだ文、読込中、失敗）は createHelpOpener を呼ぶたびに別に持つ。3つのHelpを同時に
// 開いても、1つの読み直しや失敗がほかの窓の中身を変えないようにするため（表示言語を変えると開いている窓が
// 全部描き直されるので、状態を共有すると別のHelpの文や失敗が出る）。
//
// 表示はすべて ui/window の部品で組み立て、文字列は textContent か Markdown の木として
// 入れる。HTML文字列を使わない。

import { app } from "../../../../../scripts/app.js";
import { api } from "../../../../../scripts/api.js";
import { createWindow } from "./panel.js";
import { el } from "./dom.js";
import { renderMarkdown, extractLanguageSection } from "./markdown.js";

// 題を除く文字（題は呼ぶ側が言語ごとに渡す）
const WORDS = {
    en: {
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

// 題の後ろに付ける語（「Ayaori Profile Selector Help」等）
const HELP_WORD = { en: "Help", ja: "ヘルプ", "zh-CN": "帮助", "zh-TW": "說明" };

// ComfyUI frontend の CSS は ul・ol の印と字下げを消すので、箇条書きの区切りが見えるように付け直す
const STYLE_ID = "ayaori-help-style";
const STYLE = `
.ayaori-sh-bar { display: flex; gap: 4px; margin-bottom: 8px; justify-content: flex-end; }
.ayaori-sh-content h1, .ayaori-sh-content h2, .ayaori-sh-content h3 { margin: .6em 0 .3em; }
.ayaori-sh-content h1 { font-size: 1.3em; } .ayaori-sh-content h2 { font-size: 1.15em; }
.ayaori-sh-content h3 { font-size: 1.05em; }
.ayaori-sh-content p, .ayaori-sh-content ul, .ayaori-sh-content ol { margin: .3em 0; }
.ayaori-sh-content ul { list-style: disc; padding-left: 1.4em; }
.ayaori-sh-content ol { list-style: decimal; padding-left: 1.6em; }
.ayaori-sh-content pre { background: rgba(0,0,0,.3); padding: 6px 8px; border-radius: 4px;
  white-space: pre-wrap; word-break: break-word; }
.ayaori-sh-content code { background: rgba(0,0,0,.25); padding: 0 3px; border-radius: 3px; }
.ayaori-sh-content pre code { background: none; padding: 0; }
.ayaori-sh-content table { border-collapse: collapse; } .ayaori-sh-content th,
.ayaori-sh-content td { border: 1px solid var(--border-color, #555); padding: 2px 6px; }
.ayaori-sh-content blockquote { border-left: 3px solid var(--border-color, #555); margin: .3em 0;
  padding-left: 8px; opacity: .9; }
`;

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

// nodeType: ノードの種類の名前（外枠の対象の選択に使う）。displayName: 題の前半とノードの表示名。
// route: 読む backend の route。logName: consoleに出す名前。
// 返す関数 openHelp(node, openOptions) の openOptions は外枠（panel.js）の open へそのまま渡す
// （besideRect を渡すと、そのウインドウの横に開く）
export function createHelpOpener({ nodeType, displayName, route, logName }) {
    const dictionary = {};
    for (const [lang, words] of Object.entries(WORDS)) {
        dictionary[lang] = { ...words, title: `${displayName} ${HELP_WORD[lang]}` };
    }

    let helpWindow = null;
    let payload = null;     // 最後に受け取った backend の応答（status が ok のもの）
    let loadError = null;   // 取得の失敗（応答の error_kind があれば持つ）
    let loading = false;

    async function loadPayload() {
        loading = true;
        loadError = null;
        helpWindow?.redraw();
        try {
            const response = await api.fetchApi(route);
            const data = await response.json().catch(() => null);
            if (!response.ok || !data || data.status !== "ok" || typeof data.markdown !== "string") {
                console.warn(`[Ayaori] ${logName} help request failed`, response.status, data && data.error_kind);
                payload = null;
                loadError = { kind: data?.error_kind || null };
            } else {
                payload = data;
            }
        } catch (error) {
            console.warn(`[Ayaori] ${logName} help request failed`, error);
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
            console.warn(`[Ayaori] ${logName} help display failed`, error);
            content.appendChild(el(doc, "p", { className: "ayaori-window-error", text: t("fetchError") }));
        }
    }

    return function openHelp(node, openOptions = {}) {
        ensureStyle();
        if (!helpWindow) {
            helpWindow = createWindow({
                nodeType,
                displayName,
                dictionary,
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
    };
}
