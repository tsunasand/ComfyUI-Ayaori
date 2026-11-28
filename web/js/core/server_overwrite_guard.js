// Ayaori Prompt Serverの上書きの前の確認。
//
// positive 等を消す操作（Random_Prompt、Load）の前に、欄が読込元fileの保存内容と同じかを backend に
// 問い合わせ、未保存なら確認する。問合せは非同期なので、操作ごとに世代番号を進め、開始時の状態と
// 変わっていたら古い結果を反映しない。
//
// ComfyUIのappをimportしない（Nodeのtestから偽のノードへ当てるため）。通信と確認は deps で受け取る。

import { effectiveModelFamily } from "./model_family_source.js";
import { nodeText } from "../shared/node_language.js";

export const SAVED_STATE_ROUTE = "/ayaori/prompt_saved_state";

// 操作ごとに比べる欄（その操作で消える欄だけ）
export const FIELDS = Object.freeze({
    random: Object.freeze(["prompt_text", "negative_prompt"]),
    load: Object.freeze(["prompt_text", "negative_prompt", "memo", "model_family", "content_rating"]),
    // 窓の「クリア」で保存済みかを比べる欄。prompt名・thumbnail等も空にするが、失うと困るのは本文だけ
    clear: Object.freeze(["prompt_text", "negative_prompt", "memo"]),
});
const TEXT_FIELDS = new Set(["prompt_text", "negative_prompt", "memo"]);

function widget(node, name) {
    return (node.widgets || []).find(w => w.name === name) || null;
}

function valueOf(node, name) {
    const w = widget(node, name);
    return w && w.value !== undefined && w.value !== null ? String(w.value) : "";
}

// 確認を伴う操作、またはそれを古くする操作の開始。Load もノードの世代を共有する
export function beginOperation(node) {
    node.ayaoriGuardGeneration = (node.ayaoriGuardGeneration || 0) + 1;
    return node.ayaoriGuardGeneration;
}

function snapshot(node, fieldNames) {
    return {
        generation: node.ayaoriGuardGeneration || 0,
        random: valueOf(node, "Random_Prompt"),
        fields: fieldNames.map(name => valueOf(node, name)),
    };
}

function isCurrent(node, before, fieldNames) {
    const now = snapshot(node, fieldNames);
    return now.generation === before.generation && now.random === before.random
        && now.fields.every((value, i) => value === before.fields[i]);
}

// 今の状態を控え、「まだ同じか」を答える関数を返す。確認の後も応答を待つ操作（Load）が、
// 応答を反映する直前に古くなっていないかを確かめるのに使う
export function captureState(node, fieldNames) {
    const before = snapshot(node, fieldNames);
    return () => isCurrent(node, before, fieldNames);
}

function nothingToLose(node, fieldNames) {
    return fieldNames.filter(name => TEXT_FIELDS.has(name)).every(name => valueOf(node, name) === "");
}

// 保存済みなら true。判定できない場合（応答の失敗、通信の例外）は未保存として false。
// model_family は保存で書かれる値（実効のfamily）と比べる。Config接続中は widget を書き換えない
// ため、widget の値と比べると編集していなくても未保存になる。読めない時は widget の値
async function isSaved(node, fieldNames, deps) {
    const fields = {};
    for (const name of fieldNames) fields[name] = valueOf(node, name);
    if ("model_family" in fields) {
        const family = effectiveModelFamily(node);
        if (family !== null && family !== undefined) fields.model_family = String(family);
    }
    const loaded_path = (node.properties && node.properties.ayaori_loaded_prompt_path) || "";
    try {
        const response = await deps.fetchApi(SAVED_STATE_ROUTE, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ loaded_path, fields }),
        });
        const data = await response.json();
        return Boolean(data && data.status === "success" && data.saved === true);
    } catch (error) {
        console.warn("[Ayaori] saved-state check failed", error);
        return false;
    }
}

// 書きかけ（未保存の編集）があるか。読込中があれば今の未保存の判定（backendへ問い合わせる）、
// 何も読み込んでいなければ positive・negative・memo のどれかに文字があるか（問い合わせない）
export async function hasUnsavedEdits(node, deps) {
    const loaded = (node.properties && node.properties.ayaori_loaded_prompt_path) || "";
    if (!loaded) return ["prompt_text", "negative_prompt", "memo"].some(name => valueOf(node, name) !== "");
    if (nothingToLose(node, FIELDS.load)) return false;
    return !(await isSaved(node, FIELDS.load, deps));
}

// 窓の「クリア」の前に確認が要るか。本文3欄が全部空なら要らない（読込中の有無に関わらない。prompt名だけの時も）。
// 読込中が無ければ書きかけとして要る（問い合わせない）。読込中があれば backend に問い合わせ、保存済みでなければ要る
// （判定できない場合は未保存として要る）。確認は呼出し側（窓）が出す
export async function clearNeedsConfirm(node, deps) {
    if (nothingToLose(node, FIELDS.clear)) return false;
    const loaded = (node.properties && node.properties.ayaori_loaded_prompt_path) || "";
    if (!loaded) return true;
    return !(await isSaved(node, FIELDS.clear, deps));
}

// 消す前の確認。"ok"（続行）、"cancel"（利用者が断った）、"stale"（判定中に状態が変わった）を返す。
// question(unsaved) が確認文を作る。
// 呼出し側は beginOperation と、待つ間の安全側への変更を済ませてから呼ぶ
export async function checkBeforeOverwrite(node, fieldNames, deps, { question }) {
    const before = snapshot(node, fieldNames);
    const unsaved = nothingToLose(node, fieldNames) ? false : !(await isSaved(node, fieldNames, deps));
    if (!isCurrent(node, before, fieldNames)) return "stale";
    if (!unsaved) return "ok";
    const answer = typeof deps.confirm === "function" ? Boolean(deps.confirm(question(unsaved))) : false;
    if (!isCurrent(node, before, fieldNames)) return "stale";
    return answer ? "ok" : "cancel";
}

// 確認文（OKが続行と読める文にする）。表示言語は shared/node_language.js
const TEXT = {
    en: {
        randomQuestion: "The current positive and negative prompts are not saved.\nRandom Prompt clears them. Continue?",
        loadQuestion: 'The current prompt is not saved.\nLoading "{name}" replaces it. Continue?',
    },
    ja: {
        randomQuestion: "今のpositiveとnegativeのpromptは保存されていません。\nRandom Promptにすると消えます。続けますか？",
        loadQuestion: "今のpromptは保存されていません。\n『{name}』を読み込むと置き換わります。続けますか？",
    },
    "zh-CN": {
        randomQuestion: "当前的positive和negative prompt尚未保存。\n切换到Random Prompt会清除它们。要继续吗？",
        loadQuestion: "当前的prompt尚未保存。\n加载『{name}』会将其替换。要继续吗？",
    },
    "zh-TW": {
        randomQuestion: "目前的positive和negative prompt尚未儲存。\n切換到Random Prompt會清除它們。要繼續嗎？",
        loadQuestion: "目前的prompt尚未儲存。\n載入『{name}』會將其取代。要繼續嗎？",
    },
};

export function randomQuestion() {
    return nodeText(TEXT, "randomQuestion");
}

export function loadQuestion(name) {
    return nodeText(TEXT, "loadQuestion", { name });
}
