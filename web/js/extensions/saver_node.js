// Ayaori Image Saverのノード。
//
// ノードに Help ボタン（保存しない）を置き、押すとSaverのHelpの窓（saver_help_window.js）を開く。
// Help の下に、最後に保存した画像のfolderを OS のファイルマネージャーで開くボタン（保存しない）を置く。
// 保存先は filename_format（日付・seed等）で毎回変わるので、開くのは実行の結果で返ったfolder。
// まだ保存していない時（置いた直後、ページを読み直した後）は何も開かず、status欄にそう出す
// （output 自体等の別の場所を代わりに開かない）。
// 実行結果の saver_status は共通のstatus欄（shared/node_status.js）に出す。status欄は workflow にも queue の
// prompt にも保存しない。実行がこのノードで止まった時は、止まった理由をstatus欄に出す。
// 旧版の strip_local_paths の灰色（metadata_mode が raw の間）は、Python側でこの欄が無くなるので消した。
//
// ComfyUIのappをimportしない。必要なものは installSaverNode の deps で受け取る
// （Nodeのtestから偽のノードへ当てるため）。

import { attachStatus, showExecutionErrors } from "../shared/node_status.js";
import { addGapBefore } from "../shared/node_layout.js";
import { nodeText } from "../shared/node_language.js";

export const HELP_BUTTON_LABEL = "📖 Help";   // SelectorのHelpボタンと同じ表示
export const OPEN_FOLDER_BUTTON_LABEL = "📂 Open Folder";
export const OPEN_FOLDER_ROUTE = "/ayaori/open_saver_folder";
const STATUS_NAME = "saver_status";

// folderを開けなかった時の status欄の文。開けた時は何も出さない（保存の結果の表示を残す）
const TEXT = {
    en: {
        notSavedYet: "Nothing has been saved yet. Run the workflow first.",
        folderNotFound: "The save folder was not found.",
        folderOpenFailed: "Could not open the folder.",
    },
    ja: {
        notSavedYet: "まだ保存していません。先にworkflowを実行してください。",
        folderNotFound: "保存先のフォルダが見つかりません。",
        folderOpenFailed: "フォルダを開けませんでした。",
    },
    "zh-CN": {
        notSavedYet: "尚未保存。请先运行workflow。",
        folderNotFound: "找不到保存文件夹。",
        folderOpenFailed: "无法打开文件夹。",
    },
    "zh-TW": {
        notSavedYet: "尚未儲存。請先執行workflow。",
        folderNotFound: "找不到儲存資料夾。",
        folderOpenFailed: "無法開啟資料夾。",
    },
};

// status欄は1つのノードに1つ。初めて要る時に作る
function statusOf(node, deps) {
    if (!node.ayaoriSaverStatus) node.ayaoriSaverStatus = attachStatus(node, { name: STATUS_NAME, doc: deps.document });
    return node.ayaoriSaverStatus;
}

function showStatus(node, deps, text) {
    statusOf(node, deps).setText(String(text ?? ""));
    node.graph?.setDirtyCanvas?.(true, true);
}

// 最後に保存したfolder（outputからの相対。空文字は output 自体）を開く。
// 覚えているのはノードの実体だけ（workflowにもpropertiesにも保存しない）
export async function openSavedFolder(node, deps) {
    const subfolder = node.ayaoriSaverFolder;
    if (typeof subfolder !== "string") {
        showStatus(node, deps, nodeText(TEXT, "notSavedYet"));
        return false;
    }
    let data = null;
    try {
        const response = await deps.api.fetchApi(OPEN_FOLDER_ROUTE, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ subfolder }),
        });
        data = await response.json().catch(() => null);
    } catch (error) {
        console.warn("[Ayaori] open save folder failed", error);
    }
    if (data?.status === "success") return true;
    showStatus(node, deps, nodeText(TEXT, data?.error_kind === "folder_not_found" ? "folderNotFound" : "folderOpenFailed"));
    return false;
}

// deps = {app, api, openHelp, document}
export function installSaverNode(nodeType, deps) {
    const proto = nodeType.prototype;

    const originalCreated = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = originalCreated ? originalCreated.apply(this, arguments) : undefined;
        const node = this;

        // ボタンは保存しない（frontendはwidgetのserializeを見る）
        const helpButton = node.addWidget("button", HELP_BUTTON_LABEL, null,
                                          () => deps.openHelp?.(node), { serialize: false });
        if (helpButton) {
            helpButton.serialize = false;
            // canvas表示ではノードの欄と Help の間に余白を置く（Vue表示では置かない）
            addGapBefore(node, helpButton, { app: deps.app });
        }
        const folderButton = node.addWidget("button", OPEN_FOLDER_BUTTON_LABEL, null,
                                            () => { openSavedFolder(node, deps); }, { serialize: false });
        if (folderButton) folderButton.serialize = false;
        // 止まった理由も出すので、status欄は置いた時に作る（Ayaori Size Selectorと同じ）
        statusOf(node, deps);
        // 実行がこのノードで止まったら（filename_format が output folder の外を指す等）、その理由を出す
        showExecutionErrors(deps.api, node, (message) => showStatus(node, deps, message));
        return result;
    };

    // 実行結果はwidgetの並びの一番下のstatus欄に出す。保存したfolderはボタンのために覚える
    const originalExecuted = proto.onExecuted;
    proto.onExecuted = function (message) {
        const result = originalExecuted ? originalExecuted.apply(this, arguments) : undefined;
        const subfolder = message?.images?.[0]?.subfolder;
        if (typeof subfolder === "string") this.ayaoriSaverFolder = subfolder;
        const text = message?.saver_status?.[0];
        if (text !== undefined && text !== null) showStatus(this, deps, text);
        return result;
    };
}
