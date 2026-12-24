// Ayaori Profile Selectorのノード。
//
// ノード上に残すのは ckpt_name、ウインドウを開くボタン、status、thumbnail だけ。他の設定
// （preset_set を含む）は隠し、値と保存はwidgetに残す。編集は
// ウインドウ（selector_window.js）で行う。profileの読込・保存、thumbnail、Size Selectorの候補同期、
// Managerのpreviewはここに置き、ウインドウからも同じ関数を呼ぶ。
//
// profileを読むのは、新しく置いた時、ckpt_nameを変えた時、Reloadを押した時だけ。workflowの読込
// （onConfigure。複製も同じ）では保存値を保つ。
//
// ComfyUIのappをimportしない。graphはノードの公開の参照（node.graph、graph.nodes、
// graph.getNodeById）だけを使う。必要なものは installSelectorNode の deps で受け取る。
// 通信と画像のURLは ComfyUI の api を通す（/api の付かない呼び出しは ComfyUI で廃止の予定のため）。

import { api } from "../../../../scripts/api.js";
import { findWidget } from "../ui/window/widget_bridge.js";
import { apiErrorText } from "../shared/api_error.js";
import { setupStatusWidget } from "../shared/node_status.js";
import { addGapBefore, firstVisibleWidget, hideWidget, holdMinHeightInVue, makeFlexible, GAP_TYPE } from "../shared/node_layout.js";
import { applyCandidates, resolutionOptions, sendCandidatesFrom } from "../shared/size_candidates.js";
import { nodeText } from "../shared/node_language.js";

export const SELECTOR_CLASS = "AyaoriProfileSelector";
// INPUT_TYPES由来でノード上に見せるwidget
export const SELECTOR_VISIBLE_WIDGETS = Object.freeze(["ckpt_name"]);
export const OPEN_BUTTON_LABEL = "🪟 Open Profile Window";
// Helpボタンの文字
export const HELP_BUTTON_LABEL = "📖 Help";
// thumbnailの表示域は伸び縮みする欄（Ayaori Prompt Serverと同じ最小の高さ）。置いた時はこの高さを取る
const THUMBNAIL_MIN_HEIGHT = 64;
const THUMBNAIL_INITIAL_HEIGHT = 200;
// 保存しない、ノードが足す表示用のwidget
// unet_name is the LoRA Manager receiver, never part of a profile.
const DISPLAY_WIDGETS = new Set(["display_status", "thumbnail", "unet_name"]);
// 未確定の印の隠しwidget（backendの optional）。workflowには残すが、profileには保存しない
export const UNDETERMINED_WIDGET = "sampling_undetermined";
// 読込の判定の結果 {kind, clip_only, defaults} のJSONを持つ隠しwidget（backendの optional）。
// Selectorの実行はこれを使い、判定しない。workflowには残すが、profileには保存しない
export const DETECTED_WIDGET = "sampling_detected";
// 「サンプリングの方式」の区画の欄（この順）。presetからは当てない
export const MODEL_SAMPLING_FIELDS = Object.freeze(["clip_skip", "model_sampling_method", "zsnr", "shift",
                                                    "flux_max_shift", "flux_base_shift"]);
const STATUS_SEPARATOR = " | load: ";
// core/profile_config.py の DELIMITER_EMPTY と同じ文（実行時に Selector が止まる時の文）
const DELIMITER_EMPTY = 'Ayaori Profile Selector: the delimiter is empty. Enter a delimiter, for example ", ". (delimiter_empty)';

export function isSelector(node) {
    return Boolean(node) && (node.comfyClass === SELECTOR_CLASS || node.type === SELECTOR_CLASS);
}

function graphOf(node) {
    return (node && node.graph) || null;
}

// ── Resolution label utilities ──
// 読込で target_resolutions の本文へ比を書き足すのをやめた（addResolutionLabels は削除）。
// 比は候補の文字にだけ付け、作り方は size_candidates.js に1つだけ置く（Ayaori Size Selectorが自分で取りに行く時も同じ文字）

// ── Resolution option builder for dropdown ──
export function buildResolutionOptions(resText) {
    return resolutionOptions(resText);
}

// ── Convert resolution_select widget to combo dropdown ──
export function convertResSelectToCombo(node, options) {
    // Preserve current selection index if possible（size_candidates.js の applyCandidates）
    applyCandidates(node, options);
}

// ── Size Selector candidate supply ──
//
// The one path that feeds resolution_select. Its only input is the Selector's
// current target_resolutions widget; the Manager's after-run update no
// longer carries the list, so a dropdown no longer waits on a Manager run to
// become usable.
//
// It runs on Profile Load success, on an edit commit (blur / change, never per
// keystroke) and once after a workflow finishes loading. Normalising first and
// updating once at the end keeps a half-typed "102" out of the list.
//
// graphは公開の graph.nodes で探す（以前は private の _nodes を使っていた）。
// 線をたどり、このSelectorだけに行き着くAyaori Size Selectorだけを更新する
// （size_candidates.js の sendCandidatesFrom）。つながっていないAyaori Size Selectorと、2つ以上のSelectorに
// 行き着くAyaori Size Selectorは変えない。選択は保存値の1-basedの番号で保ち、無い時だけ先頭にする。
export function syncSizeSelectorCandidates(selectorNode) {
    const widget = (selectorNode?.widgets || []).find(w => w.name === "target_resolutions");
    if (!widget) return;
    sendCandidatesFrom(selectorNode);
    graphOf(selectorNode)?.setDirtyCanvas?.(true, false);
}

// Follow the actual AYAORI_PROFILE_CONFIG wire out of a Selector and return the
// Managers on the other end. Replaces the basename guess, which reached
// Managers this Selector was never connected to.
export function managersOnConfigWire(selectorNode) {
    const found = [];
    const graph = graphOf(selectorNode);
    if (!graph || !selectorNode?.outputs) return found;

    for (const output of selectorNode.outputs) {
        if (output?.name !== "ayaori_profile_config") continue;
        for (const linkId of (output.links || [])) {
            const link = graph.links?.[linkId];
            if (!link) continue;
            // 公開APIで解決する（private fieldの _nodes_by_id を使わない）
            const target = typeof graph.getNodeById === "function" ? graph.getNodeById(link.target_id) : null;
            if (target && target.comfyClass === "AyaoriControlCenter") {
                found.push(target);
            }
        }
    }
    return found;
}

// Commit-only hook. A multiline widget's DOM element fires `change` on blur,
// which is the commit the spec asks for; `input` would fire per keystroke and
// is deliberately not used.
//
// target_resolutions はノード上で隠し、編集はウインドウで行う。ウインドウはwidgetへ書くたびに
// callbackを呼ぶので、callbackへつなぐ予備の経路は外した（つなぐと1文字ごとに同期する）。
// ウインドウの編集確定（blur）では selector_window.js が同期を呼ぶ。
function hookResolutionCommit(selectorNode) {
    const widget = (selectorNode?.widgets || []).find(w => w.name === "target_resolutions");
    if (!widget || widget._ayaoriResCommitHooked) return;

    const el = widget.inputEl;
    if (el) {
        el.addEventListener("change", () => syncSizeSelectorCandidates(selectorNode));
        el.addEventListener("blur", () => syncSizeSelectorCandidates(selectorNode));
        widget._ayaoriResCommitHooked = true;
    }
}

// ── status ──
// 読込の結果の文に、今の load_type と preset_set を続ける。後ろの部分は値が変わるたびに揃える。

function statusWidget(node) {
    return findWidget(node, "display_status");
}

export function refreshSelectorStatus(node) {
    const w = statusWidget(node);
    if (!w) return;
    const base = node.ayaoriStatusBase ?? String(w.value ?? "").split(STATUS_SEPARATOR)[0];
    const loadType = findWidget(node, "load_type")?.value ?? "";
    const presetSet = findWidget(node, "preset_set")?.value ?? "";
    // 読込の通知（family_source.notices）と、promptの区切りが空の間の案内は、後ろに1行ずつ続ける
    const lines = [`${base}${STATUS_SEPARATOR}${loadType} | set: ${presetSet}`, ...(node.ayaoriStatusNotices || [])];
    const delimiter = findWidget(node, "delimiter");
    if (delimiter && delimiter.value === "") lines.push(DELIMITER_EMPTY);
    w.value = lines.join("\n");
    if (w.inputEl) w.inputEl.value = w.value;
    node.setDirtyCanvas?.(true, false);
}

export function setSelectorStatus(node, text, notices = []) {
    node.ayaoriStatusBase = String(text);
    node.ayaoriStatusNotices = notices.map(String);
    refreshSelectorStatus(node);
}

// familyを選び直した時、1行目の読込の結果の文の family の部分（` · family …` 以降。notes を含む）を
// familyText（ウインドウの言語の「手入力、未保存」の文）に置き換える。読込の結果の頭と ` | load: …` は残す。
// 保存の成功と再読込は setSelectorStatus で文ごと置き換わるので、この印も消える
const FAMILY_PART = " · family ";

export function markFamilyEdited(node, familyText) {
    const base = node.ayaoriStatusBase ?? String(statusWidget(node)?.value ?? "").split("\n")[0].split(STATUS_SEPARATOR)[0];
    const at = base.indexOf(FAMILY_PART);
    const head = at >= 0 ? base.slice(0, at) : base;
    node.ayaoriStatusBase = head ? `${head} · ${familyText}` : String(familyText);
    refreshSelectorStatus(node);
}

// ── profileの値 ──

// 読み込んだ値をwidgetへ書く。どのmodelか（ckpt_name）とどのセットを探すか（preset_set）は
// このノードの選択であり、文書の値では書き換えない。
export function applyProfileData(node, data) {
    for (const w of (node.widgets || [])) {
        if (w.name === "ckpt_name" || w.name === "preset_set" || w.name === UNDETERMINED_WIDGET
            || w.name === DETECTED_WIDGET) continue;
        // Handle target_resolutions（本文はそのまま書き、比を書き足さない）
        if (w.name === "target_resolutions") {
            const rawRes = data["target_resolutions"] || "";
            if (rawRes) {
                w.value = rawRes;
            }
            continue;
        }
        if (data[w.name] !== undefined) {
            w.value = data[w.name];
        }
    }
}

// 保存に送る値: ノードの設定のwidget（表示用のwidget、button、preset_set を除く）
export function selectorPayload(node) {
    const payload = {};
    for (const w of (node.widgets || [])) {
        // The preset set is the Selector's search
        // setting, not part of the model's profile.
        // 未確定の印はノードのもので、profileには入れない
        if (DISPLAY_WIDGETS.has(w.name) || w.name === "preset_set" || w.name === UNDETERMINED_WIDGET
            || w.name === DETECTED_WIDGET || w.type === "button") continue;
        // 保存しない表示用のwidget（canvas表示の余白 ayaori_gap 等。serialize=false）も送らない
        if (w.serialize === false || w.type === GAP_TYPE) continue;
        payload[w.name] = w.value;
    }
    return payload;
}

// ── サンプリングの種類 ──
// 種類は読込の応答の family_source.detected.sampling（{kind, clip_only, defaults, undetermined, reason}）。ブラウザは構造の
// クラス名から種類を引く表を持たない。分かる種類（下の5つ）の時はその sampling を、それ以外（応答に無い、
// "unknown"、6種類以外の値）は null（unknown）を返す。ウインドウの設定不可と Manager の preview が使う
const SAMPLING_KINDS = new Set(["discrete", "flow", "cascade", "flux", "other"]);

export function selectorSampling(node) {
    const sampling = node?.ayaoriFamilySource?.detected?.sampling;
    return sampling && typeof sampling === "object" && SAMPLING_KINDS.has(sampling.kind) ? sampling : null;
}

// ── 未確定の印 ──
// 印は隠しwidget sampling_undetermined に、決まらない欄の名前を区画の並びで "," でつないで持つ（空は ""）。
// 読込で書き、ウインドウでその欄の値を変えた時に外し、profileの保存に成功した時に全部外す
export function undeterminedFields(node) {
    const names = new Set(String(findWidget(node, UNDETERMINED_WIDGET)?.value ?? "").split(",").map(n => n.trim()));
    return MODEL_SAMPLING_FIELDS.filter(name => names.has(name));
}

export function setUndeterminedFields(node, names) {
    const widget = findWidget(node, UNDETERMINED_WIDGET);
    if (!widget) return;
    const wanted = new Set(Array.isArray(names) ? names : []);
    const value = MODEL_SAMPLING_FIELDS.filter(name => wanted.has(name)).join(",");
    if (widget.value !== value) {
        widget.value = value;
        graphOf(node)?.setDirtyCanvas?.(true, false);
    }
}

// 読込の判定の結果を隠しwidget sampling_detected に書く。kind が6種類（unknown を含む）の時だけ
// {kind, clip_only, defaults} を書き、それ以外（無い、null、6種類以外の kind）と読込の失敗は ""（実行では unknown）
const DETECTED_KINDS = new Set([...SAMPLING_KINDS, "unknown"]);

export function setDetectedSampling(node, sampling) {
    const widget = findWidget(node, DETECTED_WIDGET);
    if (!widget) return;
    const ok = sampling && typeof sampling === "object" && DETECTED_KINDS.has(sampling.kind);
    const defaults = ok && sampling.defaults && typeof sampling.defaults === "object" && !Array.isArray(sampling.defaults)
        ? sampling.defaults : {};
    const value = ok ? JSON.stringify({ kind: sampling.kind, clip_only: sampling.clip_only ?? null, defaults }) : "";
    if (widget.value !== value) {
        widget.value = value;
        graphOf(node)?.setDirtyCanvas?.(true, false);
    }
}

export function clearUndeterminedField(node, name) {
    const current = undeterminedFields(node);
    if (current.includes(name)) setUndeterminedFields(node, current.filter(n => n !== name));
}

// ── Display-only preview on the connected Manager ──
//
// The old loop matched Managers by checkpoint basename
// and copied sampling, quality tags, resolutions and
// memo into their widgets. Two problems: a basename
// guess reaches Managers that are not wired to this
// Selector at all, and copying runtime values into a
// Manager makes the preview a second source of truth.
// The config wire is the only source now, and the
// preview writes display_info and display_status and
// nothing else.
//
// display_lora_words is excluded on purpose: it is an
// execution input carrying the !word on/off state, and
// only the Manager's own backend push, the upstream
// import and the Manager window may touch it
// (manager_node.js).
export function previewOnManagers(selectorNode, d, label, setTimer) {
    const clipSkip = d.clip_skip !== undefined ? d.clip_skip : -2;
    // 0 も値なので ?? で補う（|| だと denoise 0、opt_cfg 0 等が既定に化け、実行の値と食い違う）
    const steps = d.steps ?? 20, cfg = d.cfg ?? 7.0, denoise = d.denoise ?? 1.0;
    const sampler = d.sampler_name || "euler", scheduler = d.scheduler || "normal";
    const optSteps = d.opt_steps ?? steps, optCfg = d.opt_cfg ?? cfg, optDenoise = d.opt_denoise ?? denoise;
    const optSampler = d.opt_sampler_name || sampler, optScheduler = d.opt_scheduler || scheduler;
    const sampling = d.model_sampling_method || d.sampling || "eps";
    const zsnr = d.zsnr || false;
    // 0 も値なので ?? で既定を補う
    const shift = d.shift ?? 3.0, maxShift = d.flux_max_shift ?? 1.15, baseShift = d.flux_base_shift ?? 0.5;

    const resText = d.target_resolutions || "";
    const resLinesArr = String(resText).split("\n").map(l => l.trim()).filter(l => l);
    const resLines = resLinesArr.length || 1;
    const resLabel = resLinesArr[0] || "1024x1024";

    // 種類で使う欄だけを出す。Clip Skip は CLIPだけのmodelと unknown、5行目は種類ごと（other は出さない）
    const s = selectorSampling(selectorNode);
    const kind = s ? s.kind : "unknown";
    const clipPart = !s || s.clip_only === true ? ` | Clip Skip: ${clipSkip}` : "";
    const samplingLine = {
        discrete: `Sampling: ${sampling} | zsnr: ${zsnr}`,
        flow: `Shift: ${shift}`,
        cascade: `Shift: ${shift}`,
        flux: `Max Shift: ${maxShift} | Base Shift: ${baseShift}`,
        other: null,
        unknown: `Sampling: ${sampling} | zsnr: ${zsnr} | Shift: ${shift} | Max Shift: ${maxShift} | Base Shift: ${baseShift}`,
    }[kind];
    const infoText = [
        `Steps: ${steps} | CFG: ${cfg} | Denoise: ${denoise}`,
        `Sampler: ${sampler} | Scheduler: ${scheduler}${clipPart}`,
        `Opt Steps: ${optSteps} | Opt CFG: ${optCfg} | Opt Denoise: ${optDenoise}`,
        `Opt Sampler: ${optSampler} | Opt Scheduler: ${optScheduler}`,
        ...(samplingLine === null ? [] : [samplingLine]),
        `Resolution: ${resLabel} [1/${resLines}]`,
    ].join("\n");
    const statusText = label ? `⚠️ Preview: ${label}` : "⚠️ Preview";

    for (const manager of managersOnConfigWire(selectorNode)) {
        for (const w of (manager.widgets || [])) {
            if (w.name === "display_info") {
                w.value = infoText;
                if (w.inputEl) w.inputEl.value = infoText;
            }
            if (w.name === "display_status") {
                w.value = statusText;
                if (w.inputEl) w.inputEl.value = statusText;
            }
        }
        manager.onResize?.(manager.size);
        const ref = manager;
        setTimer(() => {
            for (const w of (ref.widgets || [])) {
                if (w.inputEl) {
                    if (w.name === "display_info") w.inputEl.value = infoText;
                    if (w.name === "display_status") w.inputEl.value = statusText;
                }
            }
            graphOf(selectorNode)?.setDirtyCanvas?.(true, false);
        }, 500);
    }
}

// ── 読込と保存（ノードとウインドウが共有する） ──

// ノード上の文（読込の結果のstatus、保存の確認）。表示言語は shared/node_language.js。
// familyの部分は全言語で「family 」で始め、区切りは " · " のまま（markFamilyEdited が " · family " を目印に
// 読込の結果の頭を取り出すため）。後ろの " | load: … | set: …" は訳さない（refreshSelectorStatus の切り出しに使う）
const TEXT = {
    en: {
        saveQuestion: "Save the current profile settings?",
        presetLoaded: "⚠️ Loaded preset {set}/{pattern}",
        profileCopied: "Copied from {model} (not saved)",
        profileLoaded: "✅ Loaded: {file}",
        sidecarLoaded: "✅ Loaded from sidecar JSON",
        notApplied: "❌ Not applied: {file} does not match this model",
        profileWord: "the profile",
        noProfile: "ℹ️ No existing profile found",
        familyPart: "family {family} ({source})",
        source_profile: "profile", source_lora_manager: "LoRA Manager", source_preset: "preset", source_none: "no family source",
        structure_verified: "structure verified", structure_unverified: "structure unverified",
        structure_mismatch: "structure mismatch", structure_not_checked: "structure not checked",
        structureOther: "structure {value}",
        variantMismatch: "variant mismatch",
        saveToKeep: "save to keep it as the profile",
        profileSaved: "✅ Saved to {file}",
        saveFailed: "❌ Error: {error}",
        saveNeedsFields: "⚠️ Set {fields} before saving",
        notInModelList: "❌ LoRA Manager sent a model that is not in the model list: {value}",
    },
    ja: {
        saveQuestion: "今のプロファイルの設定を保存しますか？",
        presetLoaded: "⚠️ プリセットを読み込みました: {set}/{pattern}",
        profileCopied: "{model}からコピーしました（未保存）",
        profileLoaded: "✅ 読み込みました: {file}",
        sidecarLoaded: "✅ sidecar JSONから読み込みました",
        notApplied: "❌ 適用しませんでした: {file} はこのモデルと合いません",
        profileWord: "プロファイル",
        noProfile: "ℹ️ 保存済みのプロファイルはありません",
        familyPart: "family {family}（{source}）",
        source_profile: "プロファイル", source_lora_manager: "LoRA Manager", source_preset: "プリセット",
        source_none: "familyの取得元なし",
        structure_verified: "構造は確認済み", structure_unverified: "構造は未確認",
        structure_mismatch: "構造が不一致", structure_not_checked: "構造は未照合",
        structureOther: "構造 {value}",
        variantMismatch: "variantが不一致",
        saveToKeep: "保存するとプロファイルになります",
        profileSaved: "✅ 保存しました: {file}",
        saveFailed: "❌ エラー: {error}",
        saveNeedsFields: "⚠️ 保存する前に {fields} を設定してください",
        notInModelList: "❌ LoRA Managerから届いたmodelはモデルの一覧にありません: {value}",
    },
    "zh-CN": {
        saveQuestion: "要保存当前配置吗？",
        presetLoaded: "⚠️ 已加载预设：{set}/{pattern}",
        profileCopied: "已从{model}复制（未保存）",
        profileLoaded: "✅ 已加载：{file}",
        sidecarLoaded: "✅ 已从sidecar JSON加载",
        notApplied: "❌ 未应用：{file} 与此模型不匹配",
        profileWord: "配置",
        noProfile: "ℹ️ 没有已保存的配置",
        familyPart: "family {family}（{source}）",
        source_profile: "配置", source_lora_manager: "LoRA Manager", source_preset: "预设", source_none: "无family来源",
        structure_verified: "结构已验证", structure_unverified: "结构未验证",
        structure_mismatch: "结构不匹配", structure_not_checked: "结构未检查",
        structureOther: "结构 {value}",
        variantMismatch: "variant不匹配",
        saveToKeep: "保存后即成为配置",
        profileSaved: "✅ 已保存：{file}",
        saveFailed: "❌ 错误：{error}",
        saveNeedsFields: "⚠️ 保存前请先设置 {fields}",
        notInModelList: "❌ LoRA Manager发送的model不在模型列表中：{value}",
    },
    "zh-TW": {
        saveQuestion: "要儲存目前的設定檔嗎？",
        presetLoaded: "⚠️ 已載入預設：{set}/{pattern}",
        profileCopied: "已從{model}複製（未儲存）",
        profileLoaded: "✅ 已載入：{file}",
        sidecarLoaded: "✅ 已從sidecar JSON載入",
        notApplied: "❌ 未套用：{file} 與此模型不符",
        profileWord: "設定檔",
        noProfile: "ℹ️ 沒有已儲存的設定檔",
        familyPart: "family {family}（{source}）",
        source_profile: "設定檔", source_lora_manager: "LoRA Manager", source_preset: "預設", source_none: "無family來源",
        structure_verified: "結構已驗證", structure_unverified: "結構未驗證",
        structure_mismatch: "結構不符", structure_not_checked: "結構未檢查",
        structureOther: "結構 {value}",
        variantMismatch: "variant不符",
        saveToKeep: "儲存後即成為設定檔",
        profileSaved: "✅ 已儲存：{file}",
        saveFailed: "❌ 錯誤：{error}",
        saveNeedsFields: "⚠️ 儲存前請先設定 {fields}",
        notInModelList: "❌ LoRA Manager傳送的model不在模型清單中：{value}",
    },
};
const FAMILY_SOURCES = new Set(["profile", "lora_manager", "preset", "none"]);
const STRUCTURES = new Set(["verified", "unverified", "mismatch", "not_checked"]);

// Where the loaded family came from and
// whether the model's structure agrees, for the status line.
export function familySourceText(resData) {
    const fs = resData?.family_source;
    if (!fs || typeof fs !== "object") return "";
    const family = resData?.data?.model_family ?? "unknown";
    const source = FAMILY_SOURCES.has(fs.source) ? nodeText(TEXT, `source_${fs.source}`) : String(fs.source);
    const parts = [nodeText(TEXT, "familyPart", { family, source }),
                   STRUCTURES.has(fs.structure) ? nodeText(TEXT, `structure_${fs.structure}`)
                       : nodeText(TEXT, "structureOther", { value: fs.structure })];
    if (fs.variant_check === "mismatch") parts.push(nodeText(TEXT, "variantMismatch"));
    for (const note of (Array.isArray(fs.notes) ? fs.notes : [])) parts.push(String(note));
    // A family that came from LoRA Manager becomes the profile's once saved.
    if (fs.source === "lora_manager") parts.push(nodeText(TEXT, "saveToKeep"));
    return parts.join(" · ");
}

// profileを読み、widgetへ反映する。応答を返す（読まなかった時は null）。
export async function loadSelectorProfile(node, deps = {}) {
    const ckptWidget = findWidget(node, "ckpt_name");
    if (!ckptWidget || !ckptWidget.value) return null;
    const setTimer = deps.setTimeout || ((fn, ms) => setTimeout(fn, ms));
    // 読込の順番。応答が来た時に後から始まった読込があれば、古い応答として何も変えない
    const loadNumber = (node.ayaoriLoadNumber = (node.ayaoriLoadNumber || 0) + 1);
    const stale = () => node.ayaoriLoadNumber !== loadNumber;

    // The preset set searched when the model has no profile.
    const presetSetWidget = findWidget(node, "preset_set");
    const presetSet = presetSetWidget ? String(presetSetWidget.value ?? "") : "default";
    // 構造の判定は読み方で変わるので、今の load_type を渡す
    const loadType = String(findWidget(node, "load_type")?.value || "checkpoint");
    let resData;
    try {
        const res = await api.fetchApi(`/ayaori/load?ckpt_name=${encodeURIComponent(ckptWidget.value)}`
                                       + `&preset_set=${encodeURIComponent(presetSet)}`
                                       + `&load_type=${encodeURIComponent(loadType)}`);
        resData = await res.json();
    } catch (err) {
        console.error("AyaoriProfileSelector: Load profile error", err);
        if (stale()) return null;
        // 読めなかったmodelの種類は分からない。前のmodelの種類と印を残さず unknown に戻す
        node.ayaoriFamilySource = null;
        setUndeterminedFields(node, []);
        setDetectedSampling(node, null);
        return null;
    }
    if (stale()) return null;

    // A failed load applies nothing and says why.
    if (resData.status === "error") {
        // 通信の失敗と同じく、種類を unknown に戻し、印を外す
        node.ayaoriFamilySource = null;
        setUndeterminedFields(node, []);
        setDetectedSampling(node, null);
        setSelectorStatus(node, "❌ " + apiErrorText(resData));
        graphOf(node)?.setDirtyCanvas?.(true, false);
        return resData;
    }

    // The backend returns every field, with the
    // defaults filled in, so not_found is applied too - the previous
    // model's values must not linger.
    // A profile that disagrees with the model comes back as the
    // defaults (structure_mismatch); those are applied too.
    const applied = (resData.status === "success" || resData.status === "fallback_success"
                     || resData.status === "not_found" || resData.status === "structure_mismatch") && Boolean(resData.data);
    if (applied) {
        applyProfileData(node, resData.data);
    }
    let base;
    if (resData.status === "fallback_success") {
        base = nodeText(TEXT, "presetLoaded", { set: resData.preset_set, pattern: resData.pattern });
    } else if (resData.status === "success") {
        base = resData.filename ? nodeText(TEXT, "profileLoaded", { file: resData.filename }) : nodeText(TEXT, "sidecarLoaded");
    } else if (resData.status === "structure_mismatch") {
        base = nodeText(TEXT, "notApplied", { file: resData.filename || nodeText(TEXT, "profileWord") });
    } else {
        base = nodeText(TEXT, "noProfile");
    }
    const familyText = familySourceText(resData);
    // 判定の結果はウインドウの分類の区画（variantの行、構造の選択肢）が使う
    const familySource = resData.family_source && typeof resData.family_source === "object" ? resData.family_source : null;
    node.ayaoriFamilySource = familySource;
    // 決まらなかった欄（profileに無いもの）に未確定の印を付ける
    setUndeterminedFields(node, familySource?.undetermined_fields);
    // 実行が使う読込の判定の結果
    setDetectedSampling(node, familySource?.detected?.sampling);
    const notices = (Array.isArray(familySource?.notices) ? familySource.notices : [])
        .map(n => n?.message).filter(m => typeof m === "string" && m);
    setSelectorStatus(node, familyText ? `${base} · ${familyText}` : base, notices);

    if ((resData.status === "success" || resData.status === "fallback_success") && resData.data) {
        previewOnManagers(node, resData.data, resData.filename
                          || (resData.pattern ? `preset ${resData.preset_set}/${resData.pattern}` : ""), setTimer);
    }
    // Profile Load is one of the three moments the
    // candidate list is refreshed.
    // 既定値を当てた読込（not_found・structure_mismatch）でも target_resolutions は
    // 変わるので、応答の値を欄へ当てた時は応答の種類によらず送る（前は success・fallback_success の時だけで、
    // Ayaori Size Selectorに前のmodelの候補が残った）
    if (applied) syncSizeSelectorCandidates(node);
    graphOf(node)?.setDirtyCanvas?.(true, false);
    return resData;
}

// presetを読み込んだ値を当てる（ウインドウの「プロファイルへ読み込む」）。profileの読込と同じく、
// Managerのpreviewと候補の同期を行う
export function applyPresetToSelector(node, presetSet, pattern, data, deps = {}) {
    const setTimer = deps.setTimeout || ((fn, ms) => setTimeout(fn, ms));
    // 「サンプリングの方式」の区画はfileごとの性質なので、presetの値を当てない。previewも
    // 実行と同じくwidgetの値（読込の値）で出す
    const applied = { ...(data || {}) };
    const shown = { ...(data || {}) };
    for (const name of MODEL_SAMPLING_FIELDS) {
        delete applied[name];
        const widget = findWidget(node, name);
        if (widget) shown[name] = widget.value;
    }
    applyProfileData(node, applied);
    setSelectorStatus(node, nodeText(TEXT, "presetLoaded", { set: presetSet, pattern }));
    previewOnManagers(node, shown, `preset ${presetSet}/${pattern}`, setTimer);
    syncSizeSelectorCandidates(node);
    graphOf(node)?.setDirtyCanvas?.(true, false);
}

// ほかのmodelのprofileの値を当てる（ウインドウの「ほかのprofileからコピー」）。プリセットの読込と同じく、
// サンプリングの方式の区画は今の値のまま。memo も元のmodel専用の書込みが紛れないよう今の値のまま。
// ckpt_name・preset_set・未確定の印と判定の結果は applyProfileData が当てない。保存はしない
export function applyCopiedProfile(node, model, data, deps = {}) {
    const setTimer = deps.setTimeout || ((fn, ms) => setTimeout(fn, ms));
    const applied = { ...(data || {}) };
    const shown = { ...(data || {}) };
    for (const name of [...MODEL_SAMPLING_FIELDS, "memo"]) {
        delete applied[name];
        const widget = findWidget(node, name);
        if (widget) shown[name] = widget.value;
    }
    applyProfileData(node, applied);
    // applyProfileData は空の target_resolutions を当てないので、コピー元の空はここで書く
    if ("target_resolutions" in applied) {
        const widget = findWidget(node, "target_resolutions");
        if (widget) widget.value = applied.target_resolutions;
    }
    setSelectorStatus(node, nodeText(TEXT, "profileCopied", { model }));
    previewOnManagers(node, shown, `copy ${model}`, setTimer);
    syncSizeSelectorCandidates(node);
    graphOf(node)?.setDirtyCanvas?.(true, false);
}

// 確認して保存する。取り消し、分類の不足のときは null を返し、何も送らない
export async function saveSelectorProfile(node) {
    if (!confirm(nodeText(TEXT, "saveQuestion"))) return null;
    const payload = selectorPayload(node);

    // Warn before sending. The backend
    // refuses the same case and is the point that decides;
    // this only saves a round trip and says which widgets
    // to fill in. Both layers exist - the route is
    // reachable without the browser.
    // Only model_family is declared; the architecture follows from it.
    const missing = ["model_family"].filter(name => {
        const value = String(payload[name] ?? "").trim();
        return !value || value === "unknown";
    });
    if (missing.length) {
        setSelectorStatus(node, nodeText(TEXT, "saveNeedsFields", { fields: missing.join(", ") }));
        graphOf(node)?.setDirtyCanvas?.(true, false);
        return null;
    }

    // 保存の応答を待つ間に別の読込が始まったら、その読込の印を外さない
    const savedCkpt = findWidget(node, "ckpt_name")?.value;
    const savedLoadNumber = node.ayaoriLoadNumber || 0;
    try {
        const res = await api.fetchApi("/ayaori/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        // 保存の後に読込が始まったか ckpt_name が変わった時は、今のmodelの印とstatusを変えない（成功・失敗とも）
        if (findWidget(node, "ckpt_name")?.value !== savedCkpt || (node.ayaoriLoadNumber || 0) !== savedLoadNumber) {
            return data;
        }
        // 保存に成功した時だけ、使う人が値を確定したものとして印を全部外す
        if (data?.status === "success") setUndeterminedFields(node, []);
        // 保存の結果の文も言語の文にする（ファイル名は応答の filename）
        setSelectorStatus(node, data.status === "success"
            ? nodeText(TEXT, "profileSaved", { file: data.filename })
            : nodeText(TEXT, "saveFailed", { error: apiErrorText(data) }));
        return data;
    } catch (err) {
        console.error("AyaoriProfileSelector: Save error", err);
        return null;
    }
}

// thumbnailの有無でノードの大きさを変えない（表示域は伸び縮みする欄。読込の後に大きさを
// computeSize へ寄せていた処理は削除）。無い時は表示域に「No thumbnail」を出す
export async function loadSelectorThumbnail(node) {
    const ckptWidget = findWidget(node, "ckpt_name");
    const imgEl = node.ayaoriThumbImg, vidEl = node.ayaoriThumbVideo, emptyEl = node.ayaoriThumbEmpty;
    if (!ckptWidget || !ckptWidget.value || !imgEl || !vidEl) return;
    let resData;
    try {
        const res = await api.fetchApi(`/ayaori/thumbnail?ckpt_name=${encodeURIComponent(ckptWidget.value)}`);
        resData = await res.json();
    } catch (err) {
        console.error("AyaoriProfileSelector: Thumbnail error", err);
        return;
    }
    if (resData.status === "success") {
        const t = new Date().getTime();
        const url = api.apiURL(`/ayaori/view_thumbnail?ckpt_name=${encodeURIComponent(ckptWidget.value)}`
                               + `&filename=${encodeURIComponent(resData.filename)}&t=${t}`);
        if (resData.format === "video") {
            imgEl.style.display = "none";
            vidEl.style.display = "block";
            vidEl.src = url;
        } else {
            vidEl.style.display = "none";
            imgEl.style.display = "block";
            imgEl.src = url;
        }
        if (emptyEl) emptyEl.style.display = "none";
    } else {
        imgEl.style.display = "none";
        vidEl.style.display = "none";
        if (emptyEl) emptyEl.style.display = "block";
    }
    graphOf(node)?.setDirtyCanvas?.(true, false);
}

// 新しく置いた時の高さ。出力pinの列と、隠していないwidgetの高さの和（thumbnailは
// THUMBNAIL_INITIAL_HEIGHT、伸び縮みする欄は最小の高さ）に、frontendがwidgetの間に取る隙間を足す
function initialHeight(node) {
    const slotHeight = globalThis.LiteGraph?.NODE_SLOT_HEIGHT ?? 20;
    const widgetHeight = globalThis.LiteGraph?.NODE_WIDGET_HEIGHT ?? 20;
    const width = node.size?.[0] ?? 0;
    // frontend 1.57 の inputs には欄ごとの入力（widget の印付き）も入るので、pin の列には数えない
    const slotInputs = (node.inputs || []).filter(input => !input?.widget);
    let height = Math.max(slotInputs.length, (node.outputs || []).length) * slotHeight;
    for (const w of node.widgets || []) {
        if (!w || w.hidden || w.options?.hidden) continue;
        let h;
        if (w.name === "thumbnail") h = THUMBNAIL_INITIAL_HEIGHT;
        else if (w.type === GAP_TYPE) h = Number(w.computeSize?.(width)?.[1]) || 0;
        else if (w.element && typeof w.options?.getMinHeight === "function") h = Number(w.options.getMinHeight()) || 0;
        else if (typeof w.computeSize === "function") h = Number(w.computeSize(width)?.[1]) || widgetHeight;
        else h = widgetHeight;
        height += h + 4;
    }
    return height + 8;
}

// multiline の欄の見出し（ノード上では隠すが、ウインドウを使わない表示でも同じ見た目にしておく）
const selectorLabelDefs = [
    { name: "target_resolutions", label: "Target Resolutions" },
    { name: "positive_quality_tag", label: "Positive Quality Tag" },
    { name: "negative_quality_tag", label: "Negative Quality Tag" },
    { name: "lora_text", label: "LoRA (&lt;lora:Name:Str,ClipStr&gt;)" },
    { name: "lora_trigger_words", label: "LoRA Trigger Words" },
    { name: "memo", label: "Memo" },
    // capabilities is a multiline text widget, so
    // the shared appearance rule applies to it like any other.
    { name: "capabilities", label: "Capabilities (JSON object)" }
];

// ── LoRA Managerからの受け口 ──

// The value comes as the callback's argument or, when the caller passes none,
// from the widget. Only an exact entry of ckpt_name's list is accepted:
// nothing is guessed from a path or a file name. Either way the
// receiver is emptied, so it never holds a value of its own.
export function receiveUnetName(node, widget, args = []) {
    const value = args.length && args[0] !== undefined ? args[0] : widget?.value;
    if (widget) widget.value = "";
    const ckptWidget = findWidget(node, "ckpt_name");
    const raw = ckptWidget?.options?.values;
    const choices = typeof raw === "function" ? raw() : raw;
    if (typeof value === "string" && value && Array.isArray(choices) && choices.includes(value)) {
        ckptWidget.value = value;
        // The same path as choosing the model by hand: profile and thumbnail.
        ckptWidget.callback?.(value);
        return true;
    }
    const shown = typeof value === "string" ? value : JSON.stringify(value);
    setSelectorStatus(node, nodeText(TEXT, "notInModelList", { value: shown }));
    graphOf(node)?.setDirtyCanvas?.(true, false);
    return false;
}

// ── ノードへの振舞いの取付け ──
//
// deps = {ComfyWidgets, app, openWindow, openHelp, document}（openHelp は Help ボタン）
export function installSelectorNode(nodeType, deps) {
    const proto = nodeType.prototype;

    const originalConfigure = proto.onConfigure;
    proto.onConfigure = function () {
        const result = originalConfigure?.apply(this, arguments);
        // workflowの読込（複製も同じ）で保存値から復元されたノード。作成時の初回の
        // profile読込をしない（読込のたびに未保存の
        // 調整値が黙ってprofileの値へ戻っていた）。ckpt_nameの変更とReload Profileでは読む
        this.ayaoriRestoredFromWorkflow = true;
        const textWidget = statusWidget(this);
        if (textWidget) {
            setupStatusWidget(textWidget, undefined, this, deps.document);
        }
        // 復元した load_type と preset_set を status の後ろへ揃える
        this.ayaoriStatusBase = undefined;
        refreshSelectorStatus(this);
        const self = this;
        // The third moment the candidate list is refreshed.
        // A workflow arrives with its values already set, so the list
        // has to be rebuilt once here or the dropdown stays at the
        // single placeholder onNodeCreated left behind.
        setTimeout(() => {
            hookResolutionCommit(self);
            syncSizeSelectorCandidates(self);
        }, 350);
        return result;
    };

    const originalCreated = proto.onNodeCreated;
    proto.onNodeCreated = function () {
        const result = originalCreated ? originalCreated.apply(this, arguments) : undefined;
        const node = this;

        // INPUT_TYPES由来の設定はウインドウで編集する。値と保存はwidgetに残す
        for (const w of [...(node.widgets || [])]) {
            if (!SELECTOR_VISIBLE_WIDGETS.includes(w.name)) hideWidget(w);
        }

        // load_type と preset_set が変わったら status の後ろを揃える
        for (const name of ["load_type", "preset_set"]) {
            const w = findWidget(node, name);
            if (!w) continue;
            const original = w.callback;
            w.callback = function (...args) {
                const r = original?.apply(this, args);
                refreshSelectorStatus(node);
                return r;
            };
        }

        // ボタンは保存しない（frontendはwidgetのserializeを見る）
        const openButton = node.addWidget("button", OPEN_BUTTON_LABEL, null,
                                          () => deps.openWindow(node), { serialize: false });
        if (openButton) openButton.serialize = false;
        // Help は開くボタンの直後（button widget）
        const helpButton = node.addWidget("button", HELP_BUTTON_LABEL, null,
                                          () => deps.openHelp?.(node), { serialize: false });
        if (helpButton) helpButton.serialize = false;
        // canvas表示では出力pinの列と最初のwidgetの間、ckpt_name と開くボタンの間に余白を置く
        addGapBefore(node, firstVisibleWidget(node), { app: deps.app });
        if (openButton) addGapBefore(node, openButton, { app: deps.app });

        // Add a read-only status widget
        try {
            const status = deps.ComfyWidgets["STRING"](node, "display_status",
                                                       ["STRING", { multiline: false, readonly: true }], deps.app).widget;
            setupStatusWidget(status, undefined, node, deps.document);
            setSelectorStatus(node, "Ready to save");
        } catch (e) {
            console.error("AyaoriProfileSelector: Error adding status widget", e);
        }

        // Add Thumbnail Widget
        // 表示域は伸び縮みする欄（最小 THUMBNAIL_MIN_HEIGHT、computeSize を持たない）。画像・動画は
        // 表示域の中で縦横比を保って収め、表示域いっぱいに絶対配置する（元の大きさが表示域の高さに効かないように。
        // Ayaori Prompt Serverのthumbnailと同じ作り）
        const doc = deps.document;
        const previewContainer = doc.createElement("div");
        previewContainer.style.position = "relative";
        previewContainer.style.width = "100%";
        previewContainer.style.height = "100%";
        previewContainer.style.boxSizing = "border-box";
        previewContainer.style.overflow = "hidden";
        previewContainer.style.display = "flex";
        previewContainer.style.justifyContent = "center";
        previewContainer.style.alignItems = "center";

        const fitMedia = (element) => {
            element.style.position = "absolute";
            element.style.inset = "0";
            element.style.width = "100%";
            element.style.height = "100%";
            element.style.maxWidth = "100%";
            element.style.maxHeight = "100%";
            element.style.objectFit = "contain";
            element.style.display = "none";
        };
        const imgEl = doc.createElement("img");
        fitMedia(imgEl);

        const vidEl = doc.createElement("video");
        fitMedia(vidEl);
        vidEl.autoplay = true;
        vidEl.loop = true;
        vidEl.muted = true;

        const emptyEl = doc.createElement("span");
        emptyEl.textContent = "No thumbnail";
        emptyEl.style.color = "#666";
        emptyEl.style.fontSize = "11px";
        emptyEl.style.display = "block";

        previewContainer.appendChild(imgEl);
        previewContainer.appendChild(vidEl);
        previewContainer.appendChild(emptyEl);
        node.ayaoriThumbImg = imgEl;
        node.ayaoriThumbVideo = vidEl;
        node.ayaoriThumbEmpty = emptyEl;
        try {
            const thumbWidget = node.addDOMWidget("thumbnail", "preview", previewContainer, { serialize: false });
            if (thumbWidget) {
                thumbWidget.serialize = false;
                makeFlexible(thumbWidget, { minHeight: THUMBNAIL_MIN_HEIGHT });
                holdMinHeightInVue(thumbWidget, THUMBNAIL_MIN_HEIGHT, deps.app);
            }
        } catch (e) {
            console.error("AyaoriProfileSelector: Error adding thumbnail widget", e);
        }

        // LoRA Manager sends a diffusion
        // model to a widget named unet_name. This frontend-only, hidden and
        // unsaved widget receives it and hands it to ckpt_name, so ckpt_name keeps
        // its name, type and values. Added last so no saved value shifts.
        const unetWidget = node.addWidget("text", "unet_name", "",
                                          (...args) => receiveUnetName(node, unetWidget, args),
                                          { serialize: false });
        if (unetWidget) {
            unetWidget.serialize = false;
            hideWidget(unetWidget);
        }

        // 新しく置いた時だけ、中身が収まる高さにする。workflowの読込では、この後に frontend が
        // 保存した大きさを入れる（onConfigure の後は大きさを変えない）
        if (node.size && typeof node.setSize === "function") {
            node.setSize([node.size[0], initialHeight(node)]);
        }

        // 見出しは隠した欄にも付けておく（multiline の欄の共通の見た目）
        const applyLabels = () => {
            for (const target of selectorLabelDefs) {
                const w = findWidget(node, target.name);
                if (w && w.inputEl && !w._ayaoriLabelApplied) {
                    w.inputEl.style.paddingTop = "22px";
                    w.inputEl.style.boxSizing = "border-box";
                    const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='250' height='20'><text x='4' y='14' fill='%2333ee66' font-family='sans-serif' font-size='10px' font-weight='bold'>${target.label}</text></svg>`;
                    w.inputEl.style.backgroundImage = `url("data:image/svg+xml;utf8,${svg}")`;
                    w.inputEl.style.backgroundRepeat = "no-repeat";
                    w.inputEl.style.backgroundPosition = "left 2px top 2px";
                    w._ayaoriLabelApplied = true;
                }
            }
        };
        setTimeout(applyLabels, 300);

        // Setup change listeners for live-preview synchronization
        setTimeout(() => {
            const ckptWidget = findWidget(node, "ckpt_name");
            if (ckptWidget) {
                const originalCallback = ckptWidget.callback;
                ckptWidget.callback = function () {
                    if (originalCallback) originalCallback.apply(this, arguments);
                    loadSelectorProfile(node);
                    loadSelectorThumbnail(node);
                };
                // Initial load: profileは新しく置いたノードだけ。workflowから復元したノードは保存値を保つ
                if (!node.ayaoriRestoredFromWorkflow) {
                    loadSelectorProfile(node);
                }
                // thumbnailは値に触らないので、復元したノード（再読込・workflowを開いた時・複製）でも読む。
                // profileの読込と同じ条件に入っていて、復元したノードでは表示されないままだった
                loadSelectorThumbnail(node);
            }
        }, 500);

        return result;
    };
}
