// Ayaori Prompt ServerのLoad、Save、Delete、thumbnail削除。
//
// 通信（ComfyUIの api.fetchApi と同じ形）と確認dialogは deps で受け取る。ComfyUIの
// appをimportしない（Nodeのtestから偽の通信で動かすため）。widgetの値は
// widget_bridge の writeWidget と同じ手順で書き込み、変更をgraphへ知らせる。

import { applyLoadResponse, folderPathToLayers, layersToFolderPath, withWarnings } from "./server_window_model.js";
import { FIELDS, beginOperation, captureState, checkBeforeOverwrite, loadQuestion } from "./server_overwrite_guard.js";
import { writeWidget } from "../ui/window/widget_bridge.js";
import { configConnected, effectiveDelimiter, effectiveModelFamily, loadFamilies } from "./model_family_source.js";
import { nodeText } from "../shared/node_language.js";

const LAYER_NAMES = ["folder_layer_1", "folder_layer_2", "folder_layer_3"];

// 確認文（表示言語は shared/node_language.js）。削除の確認はウインドウが自分の辞書の文を
// deps.deleteQuestion で渡す。これは渡されない時の既定の文（ウインドウの文と同じ訳）
const TEXT = {
    en: {
        saveQuestion: 'Save the prompt "{name}"?',
        deleteQuestion: 'Delete the prompt "{path}"?',
        deleteThumbnailQuestion: 'Delete the thumbnail of "{name}"?',
        familyQuestion: 'This prompt was saved for "{saved}". The current model family is "{current}". Load it anyway?',
        familyUnreadableQuestion: 'This prompt was saved for "{saved}". The current model family cannot be read '
            + "(connect ayaori_profile_config directly from Ayaori Profile Selector). Load it anyway?",
        // 決まった文のstatus。backendの応答のエラー（errorText の "Error: <code>"）はこの対象外
        promptDeleted: "Prompt deleted",
        thumbnailDeleted: "Thumbnail deleted",
        thumbnailUploaded: "Thumbnail uploaded",
        thumbnailAfterSaveFailed: "Saved. The image could not be made a thumbnail ({code}).",
        folderOpened: "Opened image folder",
        familyUnreadable: "Error: model_family_unreadable (connect ayaori_profile_config directly from Ayaori Profile Selector)",
        delimiterUnreadable: "Error: delimiter_unreadable (connect ayaori_profile_config directly from Ayaori Profile Selector)",
        missingPromptName: "Error: missing_prompt_name",
    },
    ja: {
        saveQuestion: "prompt『{name}』を保存しますか？",
        deleteQuestion: "prompt『{path}』を削除しますか？",
        deleteThumbnailQuestion: "『{name}』のサムネイルを削除しますか？",
        familyQuestion: "このpromptは『{saved}』用に保存されています。今のmodel familyは『{current}』です。それでも読み込みますか？",
        familyUnreadableQuestion: "このpromptは『{saved}』用に保存されています。今のmodel familyを読めません"
            + "（ayaori_profile_config をAyaori Profile Selectorから直接つないでください）。それでも読み込みますか？",
        promptDeleted: "promptを削除しました",
        thumbnailDeleted: "サムネイルを削除しました",
        thumbnailUploaded: "サムネイルを追加しました",
        thumbnailAfterSaveFailed: "保存しました。画像はサムネイルにできませんでした（{code}）",
        folderOpened: "画像のフォルダを開きました",
        familyUnreadable: "エラー: model familyを読めません。ayaori_profile_config をAyaori Profile Selectorから直接つないでください (model_family_unreadable)",
        delimiterUnreadable: "エラー: promptの区切りを読めません。ayaori_profile_config をAyaori Profile Selectorから直接つないでください (delimiter_unreadable)",
        missingPromptName: "エラー: 読み込んだpromptがありません (missing_prompt_name)",
    },
    "zh-CN": {
        saveQuestion: "保存prompt『{name}』？",
        deleteQuestion: "删除prompt『{path}』？",
        deleteThumbnailQuestion: "删除『{name}』的缩略图？",
        familyQuestion: "此prompt是为『{saved}』保存的。当前的model family是『{current}』。仍要加载吗？",
        familyUnreadableQuestion: "此prompt是为『{saved}』保存的。无法读取当前的model family"
            + "（请将 ayaori_profile_config 直接从 Ayaori Profile Selector 连接）。仍要加载吗？",
        promptDeleted: "已删除prompt",
        thumbnailDeleted: "已删除缩略图",
        thumbnailUploaded: "已添加缩略图",
        thumbnailAfterSaveFailed: "已保存。无法将图片设为缩略图（{code}）。",
        folderOpened: "已打开图片文件夹",
        familyUnreadable: "错误：无法读取model family。请将 ayaori_profile_config 直接从 Ayaori Profile Selector 连接 (model_family_unreadable)",
        delimiterUnreadable: "错误：无法读取prompt分隔符。请将 ayaori_profile_config 直接从 Ayaori Profile Selector 连接 (delimiter_unreadable)",
        missingPromptName: "错误：没有已加载的prompt (missing_prompt_name)",
    },
    "zh-TW": {
        saveQuestion: "儲存prompt『{name}』？",
        deleteQuestion: "刪除prompt『{path}』？",
        deleteThumbnailQuestion: "刪除『{name}』的縮圖？",
        familyQuestion: "此prompt是為『{saved}』儲存的。目前的model family是『{current}』。仍要載入嗎？",
        familyUnreadableQuestion: "此prompt是為『{saved}』儲存的。無法讀取目前的model family"
            + "（請將 ayaori_profile_config 直接從 Ayaori Profile Selector 連接）。仍要載入嗎？",
        promptDeleted: "已刪除prompt",
        thumbnailDeleted: "已刪除縮圖",
        thumbnailUploaded: "已新增縮圖",
        thumbnailAfterSaveFailed: "已儲存。無法將圖片設為縮圖（{code}）。",
        folderOpened: "已開啟圖片資料夾",
        familyUnreadable: "錯誤：無法讀取model family。請將 ayaori_profile_config 直接從 Ayaori Profile Selector 連接 (model_family_unreadable)",
        delimiterUnreadable: "錯誤：無法讀取prompt分隔符號。請將 ayaori_profile_config 直接從 Ayaori Profile Selector 連接 (delimiter_unreadable)",
        missingPromptName: "錯誤：沒有已載入的prompt (missing_prompt_name)",
    },
};

function widget(node, name) {
    return (node.widgets || []).find(w => w.name === name) || null;
}

function value(node, name, fallback = "") {
    const w = widget(node, name);
    return w && w.value !== undefined && w.value !== null ? w.value : fallback;
}

function setValue(node, name, next) {
    const w = widget(node, name);
    if (!w) return;
    w.value = next;
    if (w.inputEl) w.inputEl.value = next;
}

function setStatus(node, text) {
    setValue(node, "display_status", text);
}

function touched(node, deps) {
    node.onServerStateChanged?.();   // ノード上のthumbnail表示などを追従させる
    node.setDirtyCanvas?.(true, true);
    deps.graph?.change?.();
}

function applySelection(node, folderPath, name) {
    const layers = folderPathToLayers(folderPath);
    for (const layer of LAYER_NAMES) setValue(node, layer, layers[layer]);
    setValue(node, "prompt_name", name);
}

// 読込中のprompt名（ayaori_loaded_prompt_path の basename）。読込中が無ければ ""。thumbnailの対象はこれ
// （prompt_name の widget は別名保存の行き先として書き換えられるため）
function loadedPromptName(node) {
    const loaded = String((node.properties && node.properties.ayaori_loaded_prompt_path) || "");
    const base = loaded.split("/").pop() || "";
    return base.toLowerCase().endsWith(".json") ? base.slice(0, -5) : base;
}

function errorText(data, ...detailKeys) {
    const kind = (data && (data.error_kind || data.error)) || "request_failed";
    const detail = detailKeys.map(k => data && data[k]).find(Boolean);
    return `Error: ${kind}${detail ? ` (${detail})` : ""}`;
}

async function readJson(response) {
    try {
        return await response.json();
    } catch (_) {
        return null;
    }
}

async function post(deps, url, body) {
    const response = await deps.fetchApi(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
    });
    return readJson(response);
}

// ウインドウでの保存先folderの選択と、prompt名の入力は、すぐwidgetへ書き込む
// （graphへも変更を知らせる）。folder layerはRandom_Promptの範囲にも使われる
export function selectFolder(node, folderPath, deps) {
    const layers = folderPathToLayers(folderPath);
    for (const layer of LAYER_NAMES) writeWidget(node, layer, layers[layer], deps.graph, deps.canvas);
    node.onServerStateChanged?.();
}

export function setPromptName(node, name, deps) {
    writeWidget(node, "prompt_name", name, deps.graph, deps.canvas);
}

// 失敗したLoadは、選択を含むwidgetとloaded pathを元のまま残す。
// 読込で置き換わる欄が未保存なら、要求を送る前に確認する。判定中に別の操作や編集があれば
// 読み込まない。読込の応答を待つ間も同じで、その間に編集や別の操作（別のLoadを含む）が
// あれば、古い応答は成功・失敗とも反映しない
// skipCheck: 書きかけの3択で使う人が「保存」か「保存しない」を選んだ後の読込。確認を重ねない
export async function loadPrompt(node, { folderPath, name, skipCheck = false }, deps) {
    beginOperation(node);
    const stillSame = captureState(node, FIELDS.load);
    // 未保存の判定・読込・family の照合を待つ間に、Config の接続や接続元の family が
    // 変わったら反映しない（stillSame は接続元の family を見ないため、最初の待機より前に控えて比べる）
    const familyAtStart = familyState(node);
    if (!skipCheck) {
        const outcome = await checkBeforeOverwrite(node, FIELDS.load, deps, { question: () => loadQuestion(name) });
        if (outcome !== "ok") return false;
        if (familyState(node) !== familyAtStart) return false;
    }
    const layers = folderPathToLayers(folderPath);
    const query = new URLSearchParams({ ...layers, prompt_name: name }).toString();
    let data = null;
    try {
        data = await readJson(await deps.fetchApi(`/ayaori/load_prompt?${query}`));
    } catch (error) {
        console.warn("[Ayaori] Server load failed", error);
    }
    if (!stillSame()) return false;
    if (!data || data.status !== "success") {
        // 未登録の family の prompt は、表示言語の文を出し、ウインドウが「この family を登録する」を
        // 出せるよう、ファイルの値を覚える（登録して読み直すのはウインドウ）
        if (data && data.error_kind === "unsupported_model_family") {
            node.ayaoriRefusedFamily = { value: data.model_family, folderPath, name };
            setStatus(node, typeof data.message === "string" && data.message ? data.message
                : errorText(data, "error_field"));
        } else {
            setStatus(node, errorText(data, "error_field"));
        }
        touched(node, deps);
        return false;
    }
    node.ayaoriRefusedFamily = null;
    // 保存時のfamilyが今のfamilyと違えば、反映する前に確認する。確認の間に別の操作や
    // 編集、Configの接続や接続元の値の変化があれば反映しない
    // 読込の応答の family は登録の今の名前。今の family が別名や表記の揺れで同じ family を指すなら
    // 食い違いではない。名前は画面で比べず、一覧の route に聞く
    const savedFamily = data.data && data.data.model_family;
    const currentFamily = effectiveModelFamily(node);
    const same = savedFamily === currentFamily || await sameFamily(savedFamily, currentFamily);
    if (!stillSame() || familyState(node) !== familyAtStart) return false;
    if (!same) {
        if (!deps.confirm(familyQuestion(savedFamily, currentFamily))) return false;
        if (!stillSame() || familyState(node) !== familyAtStart) return false;
    }
    // Config接続中はfamilyをConfigが決めるため、model_familyと導出値のdelimiterを書き換えない
    applyLoadResponse(node, configConnected(node) ? withoutFamily(data) : data);
    applySelection(node, folderPath, name);
    setStatus(node, withWarnings(`Loaded: ${name}`, data.warnings));
    touched(node, deps);
    return true;
}

// 今の family が、保存時の family（登録の今の名前）と同じ family を指すか。読めない時は違うとして確認に回す
async function sameFamily(savedFamily, currentFamily) {
    if (currentFamily === null || currentFamily === undefined || !savedFamily) return false;
    try {
        const { matches } = await loadFamilies([currentFamily]);
        return matches[currentFamily] === savedFamily;
    } catch (error) {
        console.warn("[Ayaori] family list failed", error);
        return false;
    }
}

function familyQuestion(savedFamily, currentFamily) {
    return currentFamily === null
        ? nodeText(TEXT, "familyUnreadableQuestion", { saved: savedFamily })
        : nodeText(TEXT, "familyQuestion", { saved: savedFamily, current: currentFamily });
}

function familyState(node) {
    return JSON.stringify([configConnected(node), effectiveModelFamily(node)]);
}

function withoutFamily(response) {
    const { model_family: _family, delimiter: _delimiter, ...rest } = response.data;
    return { ...response, data: rest };
}

// 保存対象はServer自身のwidgetだけ。prompt_input、外部LoRA stack等の
// 実行時入力は送らない。model_familyは実効のfamily
// confirmed: 書きかけの3択で「保存」を選んだ後。保存の確認を重ねない
export async function savePrompt(node, { folderPath, name, confirmed = false }, deps) {
    if (!confirmed && !deps.confirm(nodeText(TEXT, "saveQuestion", { name }))) return false;
    const family = effectiveModelFamily(node);
    if (family === null) {
        // Configの接続元からfamilyを読めない。推測して保存しない
        setStatus(node, nodeText(TEXT, "familyUnreadable"));
        touched(node, deps);
        return false;
    }
    // 保存に使う promptの区切り（Selector につながっていればその delimiter、なければ ", "）
    const delimiter = effectiveDelimiter(node);
    if (delimiter === null) {
        setStatus(node, nodeText(TEXT, "delimiterUnreadable"));
        touched(node, deps);
        return false;
    }
    const layers = folderPathToLayers(folderPath);
    const payload = {
        ...layers,
        prompt_name: name,
        delimiter,
        model_family: family || "illustrious",
        content_rating: value(node, "content_rating", "sfw") || "sfw",
        prompt_text: value(node, "prompt_text"),
        negative_prompt: value(node, "negative_prompt"),
        memo: value(node, "memo"),
        loaded_path: (node.properties && node.properties.ayaori_loaded_prompt_path) || "",
    };
    let data = null;
    try {
        data = await post(deps, "/ayaori/save_prompt", payload);
    } catch (error) {
        console.warn("[Ayaori] Server save failed", error);
    }
    if (!data || data.status !== "success") {
        // Saveの拒否時は編集中のwidget内容を保つ。辞書の文（section名の誤り等）があればそれを出す
        setStatus(node, data && typeof data.message === "string" && data.message
            ? data.message : errorText(data, "error_section", "detail"));
        touched(node, deps);
        return false;
    }
    if (!node.properties) node.properties = {};
    node.properties.ayaori_loaded_prompt_path = data.loaded_path || "";
    applySelection(node, folderPath, name);
    // 書込みと再検証に成功した後だけ、positiveを保存済みのcanonical表記へ揃える
    if (typeof data.prompt_text === "string") setValue(node, "prompt_text", data.prompt_text);
    // thumbnailは保存した名前のもの（別名保存・新規保存で前のpromptの画像を残さない）
    if (typeof data.thumbnail === "string") setValue(node, "sample_image", data.thumbnail);
    setStatus(node, withWarnings(`Saved (${data.operation})`, data.warnings));
    touched(node, deps);
    return true;
}

// 窓の「クリア」。読込中のpromptを外し、本文3欄・prompt名・thumbnailの表示を空にする。保存先のfolder、
// model_family等の設定、Random_Prompt・seedは残す。ファイルは変えない（routeを呼ばない）。
// 確認と、待つ間に古くなっていないかの照合は窓が済ませてから呼ぶ
export function clearPrompt(node, deps) {
    for (const name of ["prompt_text", "negative_prompt", "memo", "prompt_name", "sample_image"]) setValue(node, name, "");
    if (!node.properties) node.properties = {};
    node.properties.ayaori_loaded_prompt_path = "";
    setStatus(node, "Cleared");
    touched(node, deps);
}

// 確認文はウインドウの表示言語で folder 付きの名前を出す（deps.deleteQuestion。無ければ TEXT の既定の文。
// 既定の文も表示言語）。
// 消すのは引数の folder と名前（ウインドウで選んでいるタイル）。保存先と prompt_name の widget は使わない
export async function deletePrompt(node, { folderPath, name }, deps) {
    if (!name) return false;
    const layers = folderPathToLayers(folderPath);
    const selection = { folder_layer_1: layers.folder_layer_1 || "default", folder_layer_2: layers.folder_layer_2,
                        folder_layer_3: layers.folder_layer_3, prompt_name: name };
    const path = `${layersToFolderPath(selection.folder_layer_1, selection.folder_layer_2, selection.folder_layer_3)}`
        + `/${selection.prompt_name}`;
    const question = typeof deps.deleteQuestion === "function"
        ? deps.deleteQuestion(path) : nodeText(TEXT, "deleteQuestion", { path });
    if (!deps.confirm(question)) return false;
    let data = null;
    try {
        data = await post(deps, "/ayaori/delete_prompt", selection);
    } catch (error) {
        console.warn("[Ayaori] Server delete failed", error);
    }
    if (!data || data.status !== "success") {
        setStatus(node, errorText(data));
        touched(node, deps);
        return false;
    }
    // 読込中を消した時は、読込中とthumbnailの表示だけを空にする。本文、名前、保存先は残し、保存すれば作り直せる。
    // 読込中でないものを消した時は widget を変えない
    if (!node.properties) node.properties = {};
    if (String(node.properties.ayaori_loaded_prompt_path || "").toLowerCase() === `${path}.json`.toLowerCase()) {
        setValue(node, "sample_image", "");
        node.properties.ayaori_loaded_prompt_path = "";
    }
    setStatus(node, nodeText(TEXT, "promptDeleted"));
    touched(node, deps);
    return true;
}

// promptは残したまま、同じ名前のthumbnailだけを消す。対象は読込中のprompt
export async function deleteThumbnail(node, deps) {
    const name = loadedPromptName(node);
    if (!name) return false;
    if (!deps.confirm(nodeText(TEXT, "deleteThumbnailQuestion", { name }))) return false;
    let data = null;
    try {
        data = await post(deps, "/ayaori/delete_prompt_thumbnail", { prompt_name: name });
    } catch (error) {
        console.warn("[Ayaori] thumbnail delete failed", error);
    }
    if (data && data.status === "success") {
        setValue(node, "sample_image", "");
        setStatus(node, nodeText(TEXT, "thumbnailDeleted"));
        touched(node, deps);
        return true;
    }
    const failed = (data && data.failed) || [];
    setStatus(node, failed.length ? `Error: ${data.error_kind} (${failed.join(", ")})` : errorText(data));
    // 一部だけ消えた場合は、残ったfileを表示する
    if (data && data.error_kind === "thumbnail_delete_incomplete") {
        setValue(node, "sample_image", failed[0] || "");
    }
    touched(node, deps);
    return false;
}

// thumbnailの追加。ブラウザが送るのは画像の中身で、元のfileには触れない。対象は読込中のprompt
// afterSave: 保存の成功の後に、別名保存の前に受け取った画像を付ける時（読込中は保存した名前になっている）。
// 失敗しても保存は済んでいるので、それが分かる文にする。成功の時は保存の結果の status を残す
export async function uploadThumbnail(node, file, deps, { afterSave = false } = {}) {
    const name = loadedPromptName(node);
    if (!name) {
        setStatus(node, nodeText(TEXT, "missingPromptName"));
        touched(node, deps);
        return false;
    }
    const form = new deps.FormData();
    form.append("prompt_name", name);
    form.append("image", file);
    let data = null;
    try {
        data = await readJson(await deps.fetchApi("/ayaori/save_prompt_image",
                                                  { method: "POST", body: form }));
    } catch (error) {
        console.warn("[Ayaori] thumbnail upload failed", error);
    }
    if (!data || data.status !== "success") {
        setStatus(node, afterSave
            ? nodeText(TEXT, "thumbnailAfterSaveFailed", { code: (data && (data.error_kind || data.error)) || "request_failed" })
            : errorText(data, "detail"));
        touched(node, deps);
        return false;
    }
    setValue(node, "sample_image", data.filename || "");
    // 新しい名前を書いた後に読み直させる（前に呼ぶと、古い名前の絵を読んでから新しい名前をもう一度読む）
    node.onServerThumbnailReplaced?.();
    if (!afterSave) setStatus(node, nodeText(TEXT, "thumbnailUploaded"));
    touched(node, deps);
    return true;
}

// 「新しいフォルダ」。ディスクに空のfolderを作る（作らないとF5で消えるため）。返すのはserverの応答
// （通信に失敗した時は null）。widget は変えない（選ぶのは作れた後にウインドウが行う）
export async function createFolder(folderPath, deps) {
    try {
        return await post(deps, "/ayaori/create_prompt_folder", folderPathToLayers(folderPath));
    } catch (error) {
        console.warn("[Ayaori] Server folder creation failed", error);
        return null;
    }
}

export async function openImageFolder(node, deps) {
    let data = null;
    try {
        data = await readJson(await deps.fetchApi("/ayaori/open_prompt_image_folder",
                                                  { method: "POST" }));
    } catch (error) {
        console.warn("[Ayaori] open folder failed", error);
    }
    setStatus(node, data && data.status === "success" ? nodeText(TEXT, "folderOpened") : errorText(data));
    touched(node, deps);
    return Boolean(data && data.status === "success");
}
