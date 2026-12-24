// Ayaori Profile Selectorのウインドウ。
//
// 「プロファイル」tab: ノードの設定の全欄（ckpt_name と preset_set を除く）、presetのセットの選択、
// Save／Reload。「プリセット」tab: セットの選択・追加・名前の変更・削除、選んだセットのpatternの一覧、
// 「プロファイルへ読み込む」、patternの名前の変更・削除、今のプロファイルをこのセットへ保存。
//
// 値はすべて対象ノードのwidgetに持ち、操作はすぐwidgetへ書く。表示中は周期的に
// widgetの値へ揃え、編集中の欄は上書きせずに変更があったことを示す。presetの中身は別の
// 編集欄を持たず、プロファイルの欄で扱う。
//
// ComfyUIのappをimportしない。graph、canvas、言語、timerは createSelectorWindow の deps で受け取る。
// 確認は confirm、名前の入力は prompt（いずれも global）、通信は ComfyUI の api.fetchApi。検査用に、意味のある要素へ
// 属性 data-ayaori を付ける（階層やclassは約束に含めない）。

import { api } from "../../../../scripts/api.js";
import { createWindow } from "../ui/window/panel.js";
import { el, option } from "../ui/window/dom.js";
import { translate } from "../ui/window/i18n.js";
import { findWidget, writeWidget } from "../ui/window/widget_bridge.js";
import { apiErrorText } from "../shared/api_error.js";
import { askChoice } from "../ui/window/choice.js";
import { setNeedsFix } from "../ui/window/needs_fix.js";
import { familiesChanged, familyChoice, loadFamilies, onFamiliesChanged } from "./model_family_source.js";
import {
    applyCopiedProfile, applyPresetToSelector, loadSelectorProfile, saveSelectorProfile, selectorPayload,
    syncSizeSelectorCandidates, refreshSelectorStatus, markFamilyEdited, selectorSampling,
    undeterminedFields, clearUndeterminedField,
} from "./selector_node.js";

const DICTIONARY = {
    en: {
        title: "Ayaori Profile Selector", target: "Target", noTarget: "(no target)", language: "Language",
        // ほかのprofileからコピー
        copyFind: "Copy from another profile", copyFilter: "Filter by model name", copyApply: "Copy",
        copyNone: "No other model has a profile of this family.", copySkipped: "{n} profile(s) could not be read.",
        copyNeedFamily: "Choose the model family first.",
        copyConfirm: "Copy the profile settings from {model}? Unsaved changes will be overwritten.", copyOk: "Copy",
        copyTargetChanged: "While the profile was being read, the model was changed or reloaded, the model family was changed, another workflow was opened, or the node was recreated, so the profile values were not copied. Please start over.",
        copyListChanged: "After the list was opened, the model was changed or reloaded, or the model family was changed. Press \"Copy from another profile\" again.",
        // 孤立profileの検索と削除
        findOrphans: "Find orphan profiles", orphanCount: "Profiles without a model: {n}",
        orphanNone: "There are no profiles without a model.", orphanSkipped: "{n} folder(s) could not be read.",
        orphanDelete: "Delete selected", orphanDeleteOk: "Delete",
        orphanConfirm: "Delete the {n} selected profile(s)? This cannot be undone.",
        orphanResult: "Deleted {deleted} profile(s).", orphanKept: "Not deleted: {label} ({reason})",
        orphanReason_model_exists: "the model file was found", orphanReason_missing: "it no longer exists",
        orphanReason_invalid: "it cannot be a target", orphanReason_remove_failed: "it could not be deleted",
        orphanReason_check_failed: "the model file could not be checked",
        close: "Close", noNode: "Select a Ayaori Profile Selector.", tabProfile: "Profile", tabPreset: "Presets",
        load: "Loading", classification: "Classification", sampling: "Sampling", optSampling: "Sampling (option)",
        modelSampling: "Model sampling", resolutions: "Resolutions", quality: "Quality tags", lora: "LoRA",
        memo: "Memo", save: "Save", reload: "Reload", presetSet: "Preset set", status: "Status",
        addSet: "Add set", renameSet: "Rename set", deleteSet: "Delete preset set", patterns: "Presets",
        noPatterns: "No presets in this set.", loadPreset: "Load into profile", renamePreset: "Rename",
        deletePreset: "Delete preset", savePreset: "Save current profile to this set", patternLabel: "Preset name",
        selectPattern: "Select a preset first.", enterPattern: "Enter a preset name.",
        changedElsewhere: "Changed elsewhere while you were editing.",
        askSetName: "New preset set name:", askRenameSet: "Rename preset set '{name}' to:",
        askDeleteSet: 'Delete the preset set "{name}" and its {count} presets ({names})?',
        askDeleteSetEmpty: 'Delete the preset set "{name}"? (It has no presets.)',
        andMore: "and {count} more", listJoiner: ", ",
        askLoadPreset: "Overwrite the profile fields with preset '{name}'?",
        askRenamePreset: "Rename preset '{name}' to:", askDeletePreset: "Delete preset '{name}'?",
        askOverwrite: "Preset '{name}' exists in this set. Overwrite it?",
        promptDelimiter: "Prompt delimiter", unregistered: "{value} (unregistered)",
        familyRegister: "Register family", familyEdit: "Edit", familyDelete: "Delete", familyRestore: "Restore bundled families",
        familyName: "Model family", structure: "Structure", notChecked: "Not checked", aliases: "Aliases (one per line)",
        registered: "Registered", ok: "OK", cancel: "Cancel", registerAnyway: "Register anyway", restore: "Restore",
        familyWorkflowChanged: "Another workflow was opened after this window was drawn, so nothing was sent. Open the form again.",
        presetTargetChanged: "While the preset was loading, the model was changed or reloaded (even the same model), another workflow was opened, or the node was recreated, so the preset was not applied. Load it again if you still want it.",
        presetWindowStale: "Another workflow was opened or the node was recreated after this window was drawn, so the preset was not loaded. Open the window again.",
        askSimilar: '"{name}" is similar to {similar}. Register it anyway?',
        askDeleteFamily: 'Delete the family "{name}"? Profiles and presets that use this family will stop in Ayaori Prompt Server.',
        familyInUse: "Cannot delete: {count} saved prompts use this family (first: {first}).",
        askRestoreStructure: 'Restore the structure of "{name}" to the bundled value ({bundled})?',
        variant: "Variant", variantDetected: "{name} (detected from the file)", variantRegister: "Register as a variant",
        variantDelete: "Delete variant", askVariantName: "Variant name:", askDeleteVariant: 'Delete the variant "{name}"?',
        familyEdited: "family {value} (edited, not saved) · structure not checked",
        numberAdjusted: "Adjusted to the range {min}–{max} (step {step}).",
        // 種類を判定できないmodelの「サンプリングの方式」の区画の案内
        samplingUndetermined: "Some model sampling settings could not be determined",
    },
    ja: {
        title: "Ayaori Profile Selector", target: "対象", noTarget: "（対象なし）", language: "言語",
        // ほかのprofileからコピー
        copyFind: "ほかのprofileからコピー", copyFilter: "modelの名前で絞り込む", copyApply: "コピー",
        copyNone: "同じfamilyのprofileを持つほかのmodelはありません", copySkipped: "読み込めなかったprofile: {n}件",
        copyNeedFamily: "先にmodel familyを選んでください", copyConfirm: "{model}のprofileの値をコピーしますか？未保存の変更は上書きされます。",
        copyOk: "コピー",
        copyTargetChanged: "profileの読込中に、モデルの変更または読み直し、model familyの変更、別のworkflowを開く操作、ノードの作り直しのいずれかが行われたため、profileの値はコピーされませんでした。最初からやり直してください。",
        copyListChanged: "一覧を開いた後に、モデルの変更または読み直し、model familyの変更のいずれかが行われました。もう一度「ほかのprofileからコピー」を押してください。",
        // 孤立profileの検索と削除
        findOrphans: "孤立profileを検索", orphanCount: "model本体が見つからないprofile: {n}件",
        orphanNone: "model本体が見つからないprofileはありません", orphanSkipped: "読み込めなかったfolder: {n}個",
        orphanDelete: "選択したprofileを削除", orphanDeleteOk: "削除", orphanConfirm: "選択した{n}件のprofileを削除しますか？この操作は元に戻せません。",
        orphanResult: "{deleted}件のprofileを削除しました。", orphanKept: "削除しなかったprofile: {label}（{reason}）",
        orphanReason_model_exists: "model本体が存在します", orphanReason_missing: "既に存在しません",
        orphanReason_invalid: "削除の対象外です", orphanReason_remove_failed: "削除に失敗しました",
        orphanReason_check_failed: "model本体の有無を確認できませんでした",
        close: "閉じる", noNode: "Ayaori Profile Selectorを選んでください。", tabProfile: "プロファイル",
        tabPreset: "プリセット", load: "読込", classification: "分類", sampling: "サンプリング",
        optSampling: "サンプリング（オプション）", modelSampling: "サンプリングの方式", resolutions: "解像度",
        quality: "quality tag", lora: "LoRA", memo: "メモ", save: "保存", reload: "再読込",
        presetSet: "プリセット集", status: "状態", addSet: "プリセット集を追加", renameSet: "プリセット集の名前を変更",
        deleteSet: "プリセット集ごと削除", patterns: "プリセット", noPatterns: "このプリセット集にプリセットはありません。",
        loadPreset: "プロファイルへ読み込む", renamePreset: "名前を変更", deletePreset: "プリセットを削除",
        savePreset: "今のプロファイルをこのプリセット集へ保存", patternLabel: "プリセット名",
        selectPattern: "先にプリセットを選んでください。", enterPattern: "プリセット名を入力してください。",
        changedElsewhere: "編集中に別の経路で変更されました。",
        askSetName: "新しいプリセット集の名前:", askRenameSet: "プリセット集「{name}」の新しい名前:",
        askDeleteSet: "プリセット集『{name}』と中のプリセット{count}件（{names}）を削除しますか？",
        askDeleteSetEmpty: "プリセット集『{name}』を削除しますか？（中のプリセットはありません）",
        andMore: "ほか {count} 件", listJoiner: "、",
        askLoadPreset: "プロファイルの欄をプリセット「{name}」で上書きしますか？",
        askRenamePreset: "プリセット「{name}」の新しい名前:", askDeletePreset: "プリセット「{name}」を削除しますか？",
        askOverwrite: "プリセット「{name}」はこのプリセット集にあります。上書きしますか？",
        promptDelimiter: "promptの区切り", unregistered: "{value}（未登録）",
        familyRegister: "familyを登録", familyEdit: "編集", familyDelete: "削除", familyRestore: "同梱の登録を戻す",
        familyName: "モデルファミリー", structure: "構造", notChecked: "照合しない", aliases: "別名（1行に1つ）",
        registered: "登録済み", ok: "OK", cancel: "キャンセル", registerAnyway: "それでも登録する", restore: "戻す",
        familyWorkflowChanged: "この画面を表示した後に別のworkflowが開かれたため、送信しませんでした。画面を開き直してください",
        presetTargetChanged: "プリセットの読込中に、モデルの変更か読み直し（同じモデルを含む）、別のworkflowを開く操作、ノードの作り直しのどれかがあったため、プリセットを適用しませんでした。必要ならもう一度読み込んでください",
        presetWindowStale: "この画面を表示した後に別のworkflowが開かれたか、ノードが作り直されたため、プリセットを読み込みませんでした。画面を開き直してください",
        askSimilar: "「{name}」は {similar} と似ています。それでも登録しますか？",
        askDeleteFamily: "family「{name}」を削除しますか？このfamilyを使うprofileとpresetは、Serverで止まります。",
        familyInUse: "削除できません: このfamilyで保存したpromptが{count}件あります（1件目: {first}）。",
        askRestoreStructure: "「{name}」の構造を同梱の値（{bundled}）に戻しますか？",
        variant: "variant", variantDetected: "{name}（ファイルから判定）", variantRegister: "variantとして登録",
        variantDelete: "variantを削除", askVariantName: "variantの名前:", askDeleteVariant: "variant「{name}」を削除しますか？",
        familyEdited: "family {value}（手入力、未保存）· 構造は未照合",
        numberAdjusted: "{min}〜{max}の範囲（刻み{step}）に直しました",
        samplingUndetermined: "サンプリングの方式の一部を判定できませんでした",
    },
    "zh-CN": {
        title: "Ayaori Profile Selector", target: "对象", noTarget: "（无对象）", language: "语言",
        // ほかのprofileからコピー
        copyFind: "从其他profile复制", copyFilter: "按model名称筛选", copyApply: "复制", copyNone: "没有其他model拥有同一family的profile",
        copySkipped: "有{n}个profile无法读取", copyNeedFamily: "请先选择model family",
        copyConfirm: "要复制{model}的profile设置值吗？未保存的更改将被覆盖。", copyOk: "复制",
        copyTargetChanged: "读取profile期间，模型被更改或重新加载、model family被更改、打开了其他workflow，或节点被重新创建，因此未复制profile的值。请从头再试。",
        copyListChanged: "打开列表后，模型被更改或重新加载，或model family被更改。请再次点击「从其他profile复制」。",
        // 孤立profileの検索と削除
        findOrphans: "查找孤立profile", orphanCount: "缺少model文件的profile：{n}个", orphanNone: "没有缺少model文件的profile",
        orphanSkipped: "有{n}个folder无法读取", orphanDelete: "删除所选", orphanDeleteOk: "删除",
        orphanConfirm: "要删除所选的{n}个profile吗？此操作无法撤销。", orphanResult: "已删除{deleted}个。",
        orphanKept: "未删除：{label}（{reason}）", orphanReason_model_exists: "找到了model文件", orphanReason_missing: "已不存在",
        orphanReason_invalid: "不能作为对象", orphanReason_remove_failed: "无法删除",
        orphanReason_check_failed: "无法确认model文件是否存在",
        close: "关闭", noNode: "请选择Ayaori Profile Selector。", tabProfile: "配置", tabPreset: "预设",
        load: "加载", classification: "分类", sampling: "采样", optSampling: "采样（选项）",
        modelSampling: "模型采样", resolutions: "分辨率", quality: "quality tag", lora: "LoRA", memo: "备注",
        save: "保存", reload: "重新加载", presetSet: "预设集", status: "状态", addSet: "添加预设集",
        renameSet: "重命名预设集", deleteSet: "删除整个预设集", patterns: "预设", noPatterns: "此预设集中没有预设。",
        loadPreset: "加载到配置", renamePreset: "重命名", deletePreset: "删除预设", savePreset: "将当前配置保存到此预设集",
        patternLabel: "预设名称", selectPattern: "请先选择预设。", enterPattern: "请输入预设名称。",
        changedElsewhere: "编辑期间已在其他地方被修改。",
        askSetName: "新预设集名称:", askRenameSet: "将预设集「{name}」重命名为:",
        askDeleteSet: "删除预设集『{name}』及其中的{count}个预设（{names}）？",
        askDeleteSetEmpty: "删除预设集『{name}』？（其中没有预设）",
        andMore: "另外 {count} 个", listJoiner: "、",
        askLoadPreset: "用预设「{name}」覆盖配置字段？", askRenamePreset: "将预设「{name}」重命名为:",
        askDeletePreset: "删除预设「{name}」？", askOverwrite: "此预设集中已有预设「{name}」。覆盖吗？",
        promptDelimiter: "prompt分隔符", unregistered: "{value}（未注册）",
        familyRegister: "注册family", familyEdit: "编辑", familyDelete: "删除", familyRestore: "恢复内置的注册",
        familyName: "model family", structure: "结构", notChecked: "不核对", aliases: "别名（每行一个）",
        registered: "已注册", ok: "OK", cancel: "取消", registerAnyway: "仍要注册", restore: "恢复",
        familyWorkflowChanged: "显示此窗口后打开了其他workflow，因此未发送。请重新打开。",
        presetTargetChanged: "读取预设期间，模型被更改或重新读取（包括同一模型）、打开了其他workflow，或节点被重新创建，因此未应用该预设。如有需要，请重新读取。",
        presetWindowStale: "显示此窗口后打开了其他workflow或节点被重新创建，因此未读取预设。请重新打开窗口。",
        askSimilar: "「{name}」与 {similar} 相似。仍要注册吗？",
        askDeleteFamily: "删除family「{name}」？使用此family的profile和preset会在 Server 中停止。",
        familyInUse: "无法删除: 有{count}个prompt使用此family保存（第1个: {first}）。",
        askRestoreStructure: "将「{name}」的结构恢复为内置的值（{bundled}）？",
        variant: "variant", variantDetected: "{name}（从文件判定）", variantRegister: "注册为variant",
        variantDelete: "删除variant", askVariantName: "variant名称:", askDeleteVariant: "删除variant「{name}」？",
        familyEdited: "family {value}（手动输入，未保存）· 结构未检查",
        numberAdjusted: "已调整到{min}〜{max}的范围（步长{step}）",
        samplingUndetermined: "无法判定部分模型采样设置",
    },
    "zh-TW": {
        title: "Ayaori Profile Selector", target: "對象", noTarget: "（無對象）", language: "語言",
        // ほかのprofileからコピー
        copyFind: "從其他profile複製", copyFilter: "依model名稱篩選", copyApply: "複製", copyNone: "沒有其他model擁有同一family的profile",
        copySkipped: "有{n}個profile無法讀取", copyNeedFamily: "請先選擇model family",
        copyConfirm: "要複製{model}的profile設定值嗎？未儲存的變更將被覆寫。", copyOk: "複製",
        copyTargetChanged: "讀取profile期間，模型被變更或重新載入、model family被變更、開啟了其他workflow，或節點被重新建立，因此未複製profile的值。請從頭再試一次。",
        copyListChanged: "開啟清單後，模型被變更或重新載入，或model family被變更。請再次點擊「從其他profile複製」。",
        // 孤立profileの検索と削除
        findOrphans: "尋找孤立profile", orphanCount: "缺少model檔案的profile：{n}個", orphanNone: "沒有缺少model檔案的profile",
        orphanSkipped: "有{n}個folder無法讀取", orphanDelete: "刪除所選", orphanDeleteOk: "刪除",
        orphanConfirm: "要刪除所選的{n}個profile嗎？此操作無法復原。", orphanResult: "已刪除{deleted}個。",
        orphanKept: "未刪除：{label}（{reason}）", orphanReason_model_exists: "找到了model檔案", orphanReason_missing: "已不存在",
        orphanReason_invalid: "不能作為對象", orphanReason_remove_failed: "無法刪除",
        orphanReason_check_failed: "無法確認model檔案是否存在",
        close: "關閉", noNode: "請選擇Ayaori Profile Selector。", tabProfile: "設定檔", tabPreset: "預設",
        load: "載入", classification: "分類", sampling: "取樣", optSampling: "取樣（選項）",
        modelSampling: "模型取樣", resolutions: "解析度", quality: "quality tag", lora: "LoRA", memo: "備註",
        save: "儲存", reload: "重新載入", presetSet: "預設集", status: "狀態", addSet: "新增預設集",
        renameSet: "重新命名預設集", deleteSet: "刪除整個預設集", patterns: "預設", noPatterns: "此預設集中沒有預設。",
        loadPreset: "載入到設定檔", renamePreset: "重新命名", deletePreset: "刪除預設", savePreset: "將目前設定檔儲存到此預設集",
        patternLabel: "預設名稱", selectPattern: "請先選擇預設。", enterPattern: "請輸入預設名稱。",
        changedElsewhere: "編輯期間已在其他地方被修改。",
        askSetName: "新預設集名稱:", askRenameSet: "將預設集「{name}」重新命名為:",
        askDeleteSet: "刪除預設集『{name}』及其中的{count}個預設（{names}）？",
        askDeleteSetEmpty: "刪除預設集『{name}』？（其中沒有預設）",
        andMore: "另外 {count} 個", listJoiner: "、",
        askLoadPreset: "用預設「{name}」覆寫設定檔欄位？", askRenamePreset: "將預設「{name}」重新命名為:",
        askDeletePreset: "刪除預設「{name}」？", askOverwrite: "此預設集中已有預設「{name}」。要覆寫嗎？",
        promptDelimiter: "prompt分隔符號", unregistered: "{value}（未註冊）",
        familyRegister: "註冊family", familyEdit: "編輯", familyDelete: "刪除", familyRestore: "還原內建的註冊",
        familyName: "model family", structure: "結構", notChecked: "不核對", aliases: "別名（每行一個）",
        registered: "已註冊", ok: "OK", cancel: "取消", registerAnyway: "仍要註冊", restore: "還原",
        familyWorkflowChanged: "顯示此視窗後開啟了其他workflow，因此未送出。請重新開啟。",
        presetTargetChanged: "讀取預設期間，模型被變更或重新讀取（包括同一模型）、開啟了其他workflow，或節點被重新建立，因此未套用該預設。如有需要，請重新讀取。",
        presetWindowStale: "顯示此視窗後開啟了其他workflow或節點被重新建立，因此未讀取預設。請重新開啟視窗。",
        askSimilar: "「{name}」與 {similar} 相似。仍要註冊嗎？",
        askDeleteFamily: "刪除family「{name}」？使用此family的profile與preset會在 Server 中停止。",
        familyInUse: "無法刪除: 有{count}個prompt使用此family儲存（第1個: {first}）。",
        askRestoreStructure: "將「{name}」的結構還原為內建的值（{bundled}）？",
        variant: "variant", variantDetected: "{name}（從檔案判定）", variantRegister: "註冊為variant",
        variantDelete: "刪除variant", askVariantName: "variant名稱:", askDeleteVariant: "刪除variant「{name}」？",
        familyEdited: "family {value}（手動輸入，未儲存）· 結構未檢查",
        numberAdjusted: "已調整到{min}〜{max}的範圍（步長{step}）",
        samplingUndetermined: "無法判定部分模型取樣設定",
    },
};

// 「プロファイル」tabの区画と欄。INPUT_TYPESの全widget（ckpt_name と preset_set を除く）
const SECTIONS = [
    ["load", ["load_type", "weight_dtype", "text_encoder_1", "text_encoder_2", "text_encoder_3", "text_encoder_4",
              "text_encoder_type", "vae_name"]],
    // architecture は family から導くため欄を持たない
    // model_family と delimiter は分類の区画の専用の欄（renderClassification）で扱い、variant は欄を持たない
    // capabilities は欄も見出しも出さない（値はwidgetに残り、保存の payload には今どおり入る）
    ["classification", []],
    ["sampling", ["steps", "cfg", "denoise", "sampler_name", "scheduler"]],
    ["optSampling", ["opt_steps", "opt_cfg", "opt_denoise", "opt_sampler_name", "opt_scheduler"]],
    // clip_skip は「サンプリングの方式」の区画の先頭。種類で使わない欄は設定不可にする（SAMPLING_FIELD_USED）
    ["modelSampling", ["clip_skip", "model_sampling_method", "zsnr", "shift", "flux_max_shift", "flux_base_shift"]],
    ["resolutions", ["target_resolutions"]],
    ["quality", ["positive_quality_tag", "negative_quality_tag"]],
    ["lora", ["lora_text", "lora_trigger_words"]],
    ["memo", ["memo"]],
];
// 種類（selector_node.js の selectorSampling。unknown は null）でその欄を使うか。使わない欄は設定不可
// （disabled だけ。色は付けず、値は変えない）。unknown の時は全部使える
const SAMPLING_FIELD_USED = {
    clip_skip: s => s.clip_only === true,
    model_sampling_method: s => s.kind === "discrete",
    zsnr: s => s.kind === "discrete",
    shift: s => s.kind === "flow" || s.kind === "cascade",
    flux_max_shift: s => s.kind === "flux",
    flux_base_shift: s => s.kind === "flux",
};
const MULTILINE = new Set(["target_resolutions", "positive_quality_tag", "negative_quality_tag", "lora_text",
                           "lora_trigger_words", "memo", "capabilities"]);
const DEFAULT_SET = "default";
// 欄の名前に付ける説明（title）。同じ文を当てる欄（text_encoder_1〜4、sampling、opt_*、flux の shift、
// quality tag、LoRA）は FIELD_HELP_KEY で1つの文へまとめる。言語はウインドウと同じ
// サンプリングの方式の欄は、どの種類のmodelで使うかを説明に入れた（flux の2欄は flux_shift）。testが読むので export する
export const FIELD_HELP = {
    en: {
        load_type: "The kind of model to load.\ncheckpoint: a file that includes the VAE and text encoder\ndiffusion_model: a file with only the diffusion model (the text encoder and VAE must be set)\ngguf_unet, nunchaku: a file in that format",
        weight_dtype: "The weight type used when loading. default loads the file as it is. Not used for checkpoint.",
        text_encoder: "An external text encoder. With None, the one built into the model is used. diffusion_model needs at least one. A gguf file can also be chosen (loading it needs a node that supports gguf).",
        text_encoder_type: "The kind of external text encoder (the type of ComfyUI's CLIPLoader). Needed when there are one or two external text encoders.",
        vae_name: "An external VAE. With None, the one built into the model is used. diffusion_model needs one. A gguf file can also be chosen (loading it needs a node that supports gguf).",
        model_family: "A group of models that share the same way of writing prompts (e.g. illustrious, anima). Ayaori Prompt Server uses it to build the prompt. Required to save.",
        delimiter: "The delimiter placed between tags and words in the prompt. The default is \", \". It cannot be empty.",
        variant: "A derived model with the same structure but a different number of layers, etc. It is detected directly from the file, so it is shown only and cannot be edited.",
        clip_skip: "How many layers from the end of the text encoder to skip. Used by models whose text encoder is CLIP only (SD1.5, SDXL, etc.). -1 skips none. -2 is a common value for SD1.5 and SDXL models.",
        sampling: "The basic sampling settings. Usually passed to KSampler.",
        opt: "Optional sampling settings. Output by Ayaori Settings Receiver (the opt_ values). Intended for hires fix, detailers and the like.",
        model_sampling_method: "The training/prediction method used when generating an image from noise. Used by SD1.5, SDXL and similar models. Leave it at the default unless the model specifies otherwise.\neps: a common model\nv_prediction: a v-prediction model\nlcm: an LCM model\nx0: an x0-prediction model",
        zsnr: "zero SNR. Used by SD1.5, SDXL and similar models. Set it to True only when the model specifies it.",
        shift: "The shift value used by flow models (Anima, SD3, Z-Image, etc.). A larger value gives more steps to the noisy stage, where the composition is decided. It starts at the model's default. Change it only when the model has a recommended value.",
        flux_shift: "The shift values used by Flux models (Flux, Chroma, Qwen-Image, etc.). A value between base_shift and max_shift is used, depending on the image size.",
        target_resolutions: "Image sizes recommended for the model, made selectable in Ayaori Size Selector. Enter one \"width x height\" per line.",
        quality: "Positive and negative quality tags added to the prompt. Whether they go before or after the prompt is chosen in Ayaori Control Center.",
        lora: "LoRAs applied through Ayaori LoRA Loader when the model is used (<lora:name:strength>), and their trigger words.",
        memo: "A free memo for your own notes. Not used for generation.",
    },
    ja: {
        load_type: "読み込まれるmodelの種類です。\ncheckpoint: VAEとtext encoderを含むfile\ndiffusion_model: diffusion modelだけのfile（text encoderとVAEの設定が必要です）\ngguf_unet、nunchaku: それぞれの形式のfile",
        weight_dtype: "読み込む時の重みの型です。defaultではfileのまま読み込まれます。checkpointでは使用しません",
        text_encoder: "外付けのtext encoderです。Noneの場合はmodel内蔵のものが使用されます。diffusion_modelでは1つ以上設定が必要です。ggufのfileも選べます（読み込むにはggufに対応したノードが必要です）",
        text_encoder_type: "外付けのtext encoderの種類（ComfyUIのCLIPLoaderのtype）です。外付けが1〜2つの時に必要です",
        vae_name: "外付けのVAEです。Noneの場合はmodel内蔵のものが使用されます。diffusion_modelでは設定が必要です。ggufのfileも選べます（読み込むにはggufに対応したノードが必要です）",
        model_family: "promptの書き方が共通するmodelのまとまりです（例 illustrious、anima）。Ayaori Prompt Serverがpromptの組み立てに使用します。保存に必須です",
        delimiter: "promptのtagや語の間に入れる区切り文字です。既定は「, 」です。空にはできません",
        variant: "同じ構造で層数などが違う派生modelです。fileから直接判定されるため、表示のみで編集できません",
        clip_skip: "text encoderの最後から何層目をスキップするかを設定します。text encoderがCLIPだけのmodel（SD1.5、SDXL系等）で使用します。-1ではスキップしません。-2はSD1.5やSDXL系で一般的な値です",
        sampling: "基本のsampling設定です。通常KSamplerへ渡ります",
        opt: "オプションのsampling設定です。Ayaori Settings Receiverが出力します（opt_の値）。hires fixやdetailer等で使用することを想定しています",
        model_sampling_method: "ノイズから画像を生成する際に使用される、学習・予測の方式です。SD1.5、SDXL系等のmodelで使用します。modelに特別な指定がなければ既定のままにしてください。\neps: 一般的なmodel\nv_prediction: v-predictionのmodel\nlcm: LCMのmodel\nx0: x0-predictionのmodel",
        zsnr: "zero SNRです。SD1.5、SDXL系等のmodelで使用します。modelに指定がある場合だけTrueに設定してください",
        shift: "flow系のmodel（Anima、SD3、Z-Image等）で使用するshiftの値です。値が大きいほど、ノイズの多い段階（構図を決める段階）に多くのstepが割り当てられます。初期値はmodelの既定値です。modelに推奨値がある場合だけ変更してください",
        flux_shift: "Flux系のmodel（Flux、Chroma、Qwen-Image等）で使用するshiftの値です。画像サイズに応じて、base_shiftからmax_shiftの間の値が使われます",
        target_resolutions: "モデルごとに推奨される画像サイズを、Ayaori Size Selectorで選択できるようになります。1行ごとに「幅x高さ」を1つずつ入力します",
        quality: "promptに追加するpositiveとnegativeのquality tagです。promptの前に追加するか後ろに繋げるかはAyaori Control Centerで選択します",
        lora: "model使用時にAyaori LoRA Loaderで適用されるLoRA（<lora:名前:強さ>）と、そのtrigger wordです",
        memo: "ユーザーが自由に記録できるメモです。生成には使用しません",
    },
    "zh-CN": {
        load_type: "要加载的model的种类。\ncheckpoint: 包含VAE和text encoder的file\ndiffusion_model: 只有diffusion model的file（需要设置text encoder和VAE）\ngguf_unet、nunchaku: 对应格式的file",
        weight_dtype: "加载时的权重类型。default按file原样加载。checkpoint不使用",
        text_encoder: "外置的text encoder。为None时使用model内置的。diffusion_model至少需要设置一个。也可以选择gguf的file（加载需要支持gguf的节点）",
        text_encoder_type: "外置text encoder的种类（ComfyUI的CLIPLoader的type）。外置为1〜2个时需要",
        vae_name: "外置的VAE。为None时使用model内置的。diffusion_model需要设置。也可以选择gguf的file（加载需要支持gguf的节点）",
        model_family: "prompt写法相同的一组model（例 illustrious、anima）。Ayaori Prompt Server用它来组装prompt。保存时必填",
        delimiter: "放在prompt的tag或词语之间的分隔字符。默认为「, 」。不能为空",
        variant: "结构相同但层数等不同的派生model。直接从file判定，因此只显示、不能编辑",
        clip_skip: "设置跳过text encoder从末尾数起的几层。用于text encoder只有CLIP的model（SD1.5、SDXL系等）。-1不跳过。-2是SD1.5和SDXL系常用的值",
        sampling: "基本的sampling设置。通常传给KSampler",
        opt: "可选的sampling设置。由Ayaori Settings Receiver输出（opt_的值）。设想用于hires fix、detailer等",
        model_sampling_method: "从噪声生成图像时使用的训练・预测方式。用于SD1.5、SDXL系等model。若model没有特别指定，请保持默认。\neps: 一般的model\nv_prediction: v-prediction的model\nlcm: LCM的model\nx0: x0-prediction的model",
        zsnr: "zero SNR。用于SD1.5、SDXL系等model。仅在model有指定时设为True",
        shift: "flow系model（Anima、SD3、Z-Image等）使用的shift值。值越大，分配给噪声较多阶段（决定构图的阶段）的step越多。初始值为model的默认值。仅在model有推荐值时更改",
        flux_shift: "Flux系model（Flux、Chroma、Qwen-Image等）使用的shift值。根据图像尺寸，使用base_shift到max_shift之间的值",
        target_resolutions: "可在Ayaori Size Selector中选择该model推荐的图像尺寸。每行输入一个「宽x高」",
        quality: "添加到prompt的positive和negative的quality tag。添加在prompt前面还是后面，在Ayaori Control Center中选择",
        lora: "使用model时通过Ayaori LoRA Loader应用的LoRA（<lora:名称:强度>）及其trigger word",
        memo: "可自由记录的备忘。不用于生成",
    },
    "zh-TW": {
        load_type: "要載入的model的種類。\ncheckpoint: 包含VAE和text encoder的file\ndiffusion_model: 只有diffusion model的file（需要設定text encoder和VAE）\ngguf_unet、nunchaku: 對應格式的file",
        weight_dtype: "載入時的權重類型。default依file原樣載入。checkpoint不使用",
        text_encoder: "外接的text encoder。為None時使用model內建的。diffusion_model至少需要設定一個。也可以選擇gguf的file（載入需要支援gguf的節點）",
        text_encoder_type: "外接text encoder的種類（ComfyUI的CLIPLoader的type）。外接為1〜2個時需要",
        vae_name: "外接的VAE。為None時使用model內建的。diffusion_model需要設定。也可以選擇gguf的file（載入需要支援gguf的節點）",
        model_family: "prompt寫法相同的一組model（例 illustrious、anima）。Ayaori Prompt Server用它來組裝prompt。儲存時必填",
        delimiter: "放在prompt的tag或詞語之間的分隔字元。預設為「, 」。不能為空",
        variant: "結構相同但層數等不同的衍生model。直接從file判定，因此只顯示、不能編輯",
        clip_skip: "設定跳過text encoder從末尾數起的幾層。用於text encoder只有CLIP的model（SD1.5、SDXL系等）。-1不跳過。-2是SD1.5和SDXL系常用的值",
        sampling: "基本的sampling設定。通常傳給KSampler",
        opt: "選用的sampling設定。由Ayaori Settings Receiver輸出（opt_的值）。設想用於hires fix、detailer等",
        model_sampling_method: "從雜訊產生圖像時使用的訓練・預測方式。用於SD1.5、SDXL系等model。若model沒有特別指定，請保持預設。\neps: 一般的model\nv_prediction: v-prediction的model\nlcm: LCM的model\nx0: x0-prediction的model",
        zsnr: "zero SNR。用於SD1.5、SDXL系等model。僅在model有指定時設為True",
        shift: "flow系model（Anima、SD3、Z-Image等）使用的shift值。值越大，分配給雜訊較多階段（決定構圖的階段）的step越多。初始值為model的預設值。僅在model有建議值時變更",
        flux_shift: "Flux系model（Flux、Chroma、Qwen-Image等）使用的shift值。依圖像尺寸，使用base_shift到max_shift之間的值",
        target_resolutions: "可在Ayaori Size Selector中選擇該model建議的圖像尺寸。每行輸入一個「寬x高」",
        quality: "加到prompt的positive和negative的quality tag。加在prompt前面還是後面，在Ayaori Control Center中選擇",
        lora: "使用model時透過Ayaori LoRA Loader套用的LoRA（<lora:名稱:強度>）及其trigger word",
        memo: "可自由記錄的備忘。不用於生成",
    },
};
export const FIELD_HELP_KEY = {
    text_encoder_1: "text_encoder", text_encoder_2: "text_encoder", text_encoder_3: "text_encoder", text_encoder_4: "text_encoder",
    steps: "sampling", cfg: "sampling", denoise: "sampling", sampler_name: "sampling", scheduler: "sampling",
    opt_steps: "opt", opt_cfg: "opt", opt_denoise: "opt", opt_sampler_name: "opt", opt_scheduler: "opt",
    flux_max_shift: "flux_shift", flux_base_shift: "flux_shift",
    positive_quality_tag: "quality", negative_quality_tag: "quality", lora_text: "lora", lora_trigger_words: "lora",
};

const STYLE_ID = "ayaori-selector-window-style";
const STYLE = `
.ayaori-sw-tabs { display: flex; gap: 4px; margin-bottom: 8px; }
.ayaori-sw-tab.ayaori-active { border-color: #4c8bf5; background: rgba(76,139,245,.2); }
.ayaori-sw-section { margin: 6px 0 10px; }
.ayaori-sw-heading { font-size: 11px; color: #33ee66; font-weight: bold; margin-bottom: 4px; }
.ayaori-sw-row { display: grid; grid-template-columns: 160px 1fr; gap: 6px; align-items: center; margin: 3px 0; }
.ayaori-sw-row input[type=text], .ayaori-sw-row select, .ayaori-sw-row textarea, .ayaori-sw-bar input[type=text],
.ayaori-sw-bar select { background: var(--comfy-input-bg, #333); color: var(--input-text, #ddd);
  border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 2px 6px; min-width: 0; }
.ayaori-sw-row textarea { min-height: 44px; resize: vertical; font-family: monospace; font-size: 12px; }
.ayaori-sw-bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin: 6px 0; }
.ayaori-sw-orphans { border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 6px; margin: 4px 0; }
.ayaori-sw-orphan-row { display: block; cursor: pointer; }
.ayaori-sw-status { font-family: monospace; font-size: 11px; color: #FF9800; white-space: pre-wrap; margin: 6px 0; }
.ayaori-sw-items { display: flex; flex-direction: column; gap: 2px; margin: 4px 0 8px; max-height: 220px; overflow: auto; }
.ayaori-sw-item { text-align: left; padding: 3px 8px; border: 1px solid transparent; border-radius: 4px; cursor: pointer;
  user-select: none; color: var(--input-text, #ddd); }
.ayaori-sw-item:hover { background: rgba(255,255,255,.06); }
.ayaori-sw-item:focus-visible { outline: 1px solid #4c8bf5; }
.ayaori-sw-item[data-selected=true] { border-color: #4c8bf5; background: #4c8bf5; color: #fff; }
.ayaori-sw-row input[type=number] { background: var(--comfy-input-bg, #333); color: var(--input-text, #ddd);
  border: 1px solid var(--border-color, #555); border-radius: 4px; padding: 2px 6px; min-width: 0; }
.ayaori-sw-empty { font-size: 11px; color: #888; font-style: italic; }
.ayaori-sw-thumb { display: flex; justify-content: center; align-items: center; margin: 4px 0; }
.ayaori-sw-save-row { margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--border-color, #555); }
.ayaori-window button.ayaori-danger { color: #fff; background: #a33; border-color: #d55; }
.ayaori-window button.ayaori-danger:hover:not(:disabled) { background: #c33; }
`;
const SYNC_MS = 500;

function ensureStyle(doc) {
    if (doc.getElementById(STYLE_ID)) return;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = STYLE;
    doc.head.appendChild(style);
}

// プリセット集を消す確認。中の件数と名前（10件まで、超えた分は「ほか N 件」）
const DELETE_SET_NAMES_LIMIT = 10;
function deleteSetQuestion(t, name, presets) {
    const list = Array.isArray(presets) ? presets : [];
    if (!list.length) return t("askDeleteSetEmpty", { name });
    const shown = list.slice(0, DELETE_SET_NAMES_LIMIT);
    if (list.length > shown.length) shown.push(t("andMore", { count: list.length - shown.length }));
    return t("askDeleteSet", { name, count: list.length, names: shown.join(t("listJoiner")) });
}

function mark(element, name) {
    element.setAttribute("data-ayaori", name);
    return element;
}

function value(node, name) {
    const w = findWidget(node, name);
    return w && w.value !== undefined && w.value !== null ? w.value : "";
}

function fieldKind(widget) {
    if (!widget) return "text";
    if (Array.isArray(widget.options?.values)) return "combo";
    if (typeof widget.value === "boolean" || widget.type === "toggle") return "boolean";
    if (typeof widget.value === "number" || widget.type === "number") return "number";
    return MULTILINE.has(widget.name) || widget.type === "customtext" ? "multiline" : "text";
}

// 数値欄の範囲と刻み。widget の options は frontend 1.57 の形（INT {min, max, step: 10*step,
// step2: step}、FLOAT {min, max, round, step: 10*step, step2: step, precision}）なので、ノード定義の step は
// step2 にある。step2 が無い古い形では step の10分の1。範囲が分からない欄は数として書くだけにする
function numberSpec(widget) {
    const o = widget?.options || {};
    const finite = v => (v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? Number(v) : null);
    const min = finite(o.min);
    const max = finite(o.max);
    let step = finite(o.step2);
    if (step === null && finite(o.step) !== null) step = Number(o.step) / 10;
    if (step !== null && !(step > 0)) step = null;
    return { min, max, step, digits: step === null ? null : stepDigits(step) };
}

// 表示の桁は step の小数の桁（denoise の 0.01 は2桁、cfg の 0.1 は1桁）
function stepDigits(step) {
    const text = String(step);
    const exp = text.match(/e-(\d+)$/);
    if (exp) return Number(exp[1]) + ((text.split("e")[0].split(".")[1] || "").length);
    return (text.split(".")[1] || "").length;
}

function formatNumber(value, spec) {
    const n = Number(value);
    if (value === "" || value === null || value === undefined || !Number.isFinite(n)) return String(value ?? "");
    return spec.digits === null ? String(value) : n.toFixed(spec.digits);
}

// 範囲の外は端へ、刻みに合わない値は min からの一番近い刻みへ直す（浮動小数の誤差は step の桁で落とす）
function adjustNumber(n, spec) {
    let v = n;
    if (spec.min !== null) v = Math.max(v, spec.min);
    if (spec.max !== null) v = Math.min(v, spec.max);
    if (spec.step !== null) {
        const base = spec.min ?? 0;
        v = base + Math.round((v - base) / spec.step) * spec.step;
        if (spec.max !== null && v > spec.max) v -= spec.step;
        if (spec.min !== null && v < spec.min) v += spec.step;
        v = Number(v.toFixed(spec.digits));
    }
    return v;
}

async function requestJson(url, init) {
    const res = await api.fetchApi(url, init);
    return res.json();
}

function postJson(url, body) {
    return requestJson(url, { method: "POST", headers: { "Content-Type": "application/json" },
                              body: JSON.stringify(body) });
}

// profile の file 名の接尾辞（shared/safe_paths.py の SIDECAR_SUFFIX と同じ）
const PROFILE_SUFFIX = "_ayaprofile.json";

export function createSelectorWindow(deps) {
    let panel = null;
    let syncs = [];
    let syncTimer = null;
    let tab = "profile";
    let selectedPattern = null;
    let generation = 0;
    // 出している確認と、family の選択欄の読み直し（開いている間に登録が変わった時）
    let pendingAsks = [];
    let refillFamily = null;
    // 欄の説明の言語（描くたびにウインドウの言語へ揃える）
    let currentLanguage = "en";
    onFamiliesChanged(() => { if (panel?.isOpen()) refillFamily?.(); });

    const graph = () => deps.getGraph?.() || null;
    const canvas = () => deps.getCanvas?.() || null;
    // 今開いているworkflowの印。frontend 1.58.5の実機では、ComfyUIの言語を変えると同じ番号の
    // ノードが新しいobjectに作り直されるが、graphの id とworkflowのobjectは変わらない。別のworkflowを読み込むと、
    // graphのobjectは使い回され、同じ番号のノードもありうるが、graphの id とworkflowのobjectが変わる
    const workflowMark = () => ({ graphId: graph()?.id ?? null, workflow: deps.getWorkflow?.() ?? null });
    // 画面が結び付いたノードを、画面を描いた時（bound）と同じworkflowの時だけ番号で今のgraphから引き直す
    // （同じworkflowの中で作り直されたノードはこれで追える）。workflowが替わった、ノードが無い、種類が違う時は null
    function originNode(node, bound) {
        const now = workflowMark();
        if (now.graphId !== bound.graphId || now.workflow !== bound.workflow) return null;
        const found = graph()?.getNodeById?.(node.id) || null;
        const kind = n => n?.comfyClass || n?.type;
        return found && kind(found) === kind(node) ? found : null;
    }
    const write = (node, name, newValue) => writeWidget(node, name, newValue, graph(), canvas());

    function stopTimer() {
        if (syncTimer !== null) deps.clearInterval(syncTimer);
        syncTimer = null;
    }

    function runSyncs() {
        for (const sync of syncs) sync();
    }

    function redraw() {
        panel?.redraw();
    }

    // ── プロファイルtabの欄 ──

    function renderField(doc, t, node, name) {
        const widget = findWidget(node, name);
        const kind = fieldKind(widget);
        const notice = mark(el(doc, "div", { className: "ayaori-window-notice", text: "" }), "field_notice");
        notice.setAttribute("data-field", name);
        let input;
        if (kind === "combo") {
            input = el(doc, "select");
            // 候補はwidgetの options.values。fileを足して R で再読込すると候補だけが替わるので、
            // 選択値と候補の両方の変化を見る
            const choicesKey = () => JSON.stringify(findWidget(node, name)?.options?.values || []);
            let shownChoices = "";
            const fill = () => {
                const current = String(value(node, name));
                const values = findWidget(node, name)?.options?.values || [];
                shownChoices = choicesKey();
                while (input.firstChild) input.removeChild(input.firstChild);
                for (const v of values) input.appendChild(option(doc, v, v, String(v) === current));
                input.value = current;
            };
            fill();
            input.addEventListener("change", () => write(node, name, input.value));
            syncs.push(() => {
                if (doc.activeElement === input) return;
                if (input.value !== String(value(node, name)) || shownChoices !== choicesKey()) fill();
            });
        } else if (kind === "boolean") {
            input = el(doc, "input");
            input.type = "checkbox";
            input.checked = Boolean(value(node, name));
            input.addEventListener("change", () => write(node, name, Boolean(input.checked)));
            syncs.push(() => {
                const current = Boolean(value(node, name));
                if (input.checked !== current) input.checked = current;
            });
        } else {
            input = el(doc, kind === "multiline" ? "textarea" : "input");
            // 数値欄は type=number。min・max・step はノード定義の値、表示は step の桁
            const spec = kind === "number" ? numberSpec(widget) : null;
            const shownValue = () => (spec ? formatNumber(value(node, name), spec) : String(value(node, name)));
            if (kind === "number") {
                input.type = "number";
                if (spec.min !== null) input.setAttribute("min", String(spec.min));
                if (spec.max !== null) input.setAttribute("max", String(spec.max));
                if (spec.step !== null) input.setAttribute("step", String(spec.step));
            } else if (kind !== "multiline") {
                input.type = "text";
            }
            input.value = shownValue();
            let lastWritten = input.value;
            if (kind === "number") {
                // 確定（change）で数として書く。数にならない値は書かず、widgetの値へ（その欄の桁で）戻す。
                // 範囲の外、刻みに合わない値は直して書き、直したことをその欄の下に出す
                input.addEventListener("change", () => {
                    const raw = String(input.value).trim();
                    const parsed = Number(raw);
                    if (raw === "" || !Number.isFinite(parsed)) {
                        input.value = shownValue();
                        lastWritten = input.value;
                        return;
                    }
                    const adjusted = adjustNumber(parsed, spec);
                    write(node, name, adjusted);
                    input.value = shownValue();
                    lastWritten = input.value;
                    notice.textContent = adjusted !== parsed
                        ? t("numberAdjusted", { min: spec.min ?? "", max: spec.max ?? "", step: spec.step ?? "" }) : "";
                });
            } else {
                // 文字はすぐ書く
                input.addEventListener("input", () => {
                    lastWritten = input.value;
                    notice.textContent = "";
                    write(node, name, input.value);
                });
            }
            input.addEventListener("blur", () => {
                const current = shownValue();
                if (input.value !== current) input.value = current;
                lastWritten = current;
                // 数値欄の「直しました」は確定の後も残す（確定の直後に blur が来るため）
                if (kind !== "number") notice.textContent = "";
                // 解像度は編集の確定で Size Selector の候補へ反映する（1文字ごとには行わない）
                if (name === "target_resolutions") syncSizeSelectorCandidates(node);
            });
            syncs.push(() => {
                const current = shownValue();
                if (current === lastWritten && input.value === current) return;
                if (doc.activeElement === input) {
                    if (current !== lastWritten) notice.textContent = t("changedElsewhere");
                } else {
                    input.value = current;
                    lastWritten = current;
                    notice.textContent = "";
                }
            });
        }
        mark(input, name);
        const label = fieldLabel(doc, name, name);
        // 種類で使わない欄は設定不可。周期の同期でも合わせ直す（modelの切替え、読込の失敗で unknown へ戻る時）
        const used = SAMPLING_FIELD_USED[name];
        if (used) {
            const gate = () => {
                const sampling = selectorSampling(node);
                const off = sampling !== null && !used(sampling);
                if (input.disabled !== off) input.disabled = off;
            };
            gate();
            syncs.push(gate);
            // 未確定の印（ノードの隠しwidget）のある欄に「直す欄の表示」を付ける。値を変えた時
            // （書いた後のwidgetの値が前と違う時）にその欄の印を外す。設定不可とは別に持つ
            let prior = value(node, name);
            const showMark = () => setNeedsFix(doc, input, label, undeterminedFields(node).includes(name),
                                               undeterminedReason(t, node));
            input.addEventListener("change", () => {
                const now = value(node, name);
                if (now !== prior) clearUndeterminedField(node, name);
                prior = now;
                showMark();
            });
            showMark();
            syncs.push(() => {
                if (doc.activeElement !== input) prior = value(node, name);
                showMark();
            });
        }
        return el(doc, "div", { children: [
            el(doc, "label", { className: "ayaori-sw-row", children: [label, input] }),
            notice] });
    }

    // 印の理由。読込のstatusの sampling_undetermined の行（無ければ理由の無い文）
    function undeterminedReason(t, node) {
        const notices = Array.isArray(node?.ayaoriFamilySource?.notices) ? node.ayaoriFamilySource.notices : [];
        const line = notices.find(n => n?.code === "sampling_undetermined" && typeof n.message === "string" && n.message);
        return line ? line.message : t("samplingUndetermined");
    }

    // 欄の名前の要素。data-ayaori="field_label"、data-field に欄の名前、title に説明（ウインドウの言語）
    function fieldLabel(doc, field, text) {
        const label = mark(el(doc, "span", { text }), "field_label");
        label.setAttribute("data-field", field);
        const help = fieldHelp(field);
        if (help) label.title = help;
        return label;
    }

    function fieldHelp(field) {
        const key = FIELD_HELP_KEY[field] || field;
        const text = translate(FIELD_HELP, currentLanguage, key);
        return text === key ? "" : text;
    }

    // ── セットの選択欄（両tab共通） ──

    // trailing: 集の行の右端に置く要素（プリセットtabの「プリセット集ごと削除」）
    function renderSetSelect(doc, t, node, onChanged, trailing = null) {
        const select = mark(el(doc, "select"), "preset_set_select");
        const error = mark(el(doc, "div", { className: "ayaori-window-error", text: "" }), "preset_set_error");
        const current = () => String(value(node, "preset_set") || DEFAULT_SET);
        let knownSets = [];
        const fill = (sets) => {
            knownSets = [...sets];
            while (select.firstChild) select.removeChild(select.firstChild);
            const names = [...knownSets];
            // 一覧に無い値（消されたセット等）も、今の値として見せる
            if (!names.includes(current())) names.push(current());
            for (const name of names) select.appendChild(option(doc, name, name, name === current()));
            select.value = current();
        };
        fill([]);
        const mine = generation;
        requestJson("/ayaori/list_preset_sets").then(data => {
            if (mine !== generation) return;
            if (data && data.status === "success" && Array.isArray(data.sets)) {
                error.textContent = "";
                fill(data.sets);
            } else {
                error.textContent = apiErrorText(data);
            }
        }).catch(err => {
            if (mine === generation) error.textContent = String(err?.message || err);
        });
        select.addEventListener("change", () => {
            write(node, "preset_set", select.value);
            refreshSelectorStatus(node);
            onChanged?.();
        });
        syncs.push(() => {
            if (doc.activeElement !== select && select.value !== current()) fill(knownSets);
        });
        return el(doc, "div", { children: [
            el(doc, "div", { className: "ayaori-sw-bar", children: [el(doc, "span", { text: t("presetSet") }), select, trailing] }),
            error] });
    }

    function renderStatus(doc, t, node) {
        const status = mark(el(doc, "div", { className: "ayaori-sw-status", text: String(value(node, "display_status")) }),
                            "profile_status");
        syncs.push(() => {
            const current = String(value(node, "display_status"));
            if (status.textContent !== current) status.textContent = current;
        });
        return status;
    }

    // thumbnail（ノード上に残し、ウインドウにも出す）。ノードが読み込んだ画像・動画
    // （selector_node.js の ayaoriThumbImg／ayaoriThumbVideo）を写し、同期で追従する
    function renderThumbnail(doc, node) {
        const img = el(doc, "img");
        img.style.maxWidth = "100%";
        img.style.maxHeight = "200px";
        img.style.objectFit = "contain";
        img.style.display = "none";
        const video = el(doc, "video");
        video.style.maxWidth = "100%";
        video.style.maxHeight = "200px";
        video.style.objectFit = "contain";
        video.style.display = "none";
        video.autoplay = true;
        video.loop = true;
        video.muted = true;
        const mirror = (target, source) => {
            const visible = Boolean(source && source.src) && source.style.display !== "none";
            const src = visible ? source.src : "";
            if (target.src !== src) target.src = src;
            const display = visible ? "block" : "none";
            if (target.style.display !== display) target.style.display = display;
        };
        const sync = () => {
            mirror(img, node.ayaoriThumbImg);
            mirror(video, node.ayaoriThumbVideo);
        };
        sync();
        syncs.push(sync);
        const box = mark(el(doc, "div", { className: "ayaori-sw-thumb", children: [img, video] }), "thumbnail");
        return box;
    }

    // ── 分類の区画 ──

    // 確認はウインドウ内に出し、既定はキャンセル（choice.js）。描き直しと閉じる時は既定で終わらせる
    function ask(doc, t, host, question, okLabel) {
        const asking = askChoice(doc, host, { marker: "selector_confirm", question, defaultKey: "cancel",
            choices: [{ key: "ok", label: okLabel || t("ok") }, { key: "cancel", label: t("cancel") }] });
        pendingAsks.push(asking);
        return asking.then(key => {
            pendingAsks = pendingAsks.filter(p => p !== asking);
            return key === "ok";
        });
    }

    function cancelAsks() {
        const asks = pendingAsks;
        pendingAsks = [];
        for (const asking of asks) asking.cancel();
    }

    function clear(element) {
        while (element.firstChild) element.removeChild(element.firstChild);
    }

    const errorText = (data) => data?.message || apiErrorText(data);

    // familyの選択欄と操作。選択肢は登録の今の名前、当否（別名、表記の揺れ）は backend に聞き、自分では比べない
    function renderFamily(doc, t, node) {
        const shown = () => String(value(node, "model_family"));
        const select = mark(el(doc, "select"), "family_select");
        const error = mark(el(doc, "div", { className: "ayaori-window-error", text: "" }), "family_error");
        const register = mark(el(doc, "button", { text: t("familyRegister") }), "family_register");
        const edit = mark(el(doc, "button", { text: t("familyEdit") }), "family_edit");
        const restore = mark(el(doc, "button", { text: t("familyRestore") }), "family_restore");
        const remove = mark(el(doc, "button", { className: "ayaori-danger", text: t("familyDelete") }), "family_delete");
        remove.style.marginLeft = "auto";
        const dialogHolder = el(doc, "div");
        let families = [];
        let structures = [];
        let matched;
        let askedFor = null;
        // 登録・編集の画面を開いている間は「familyを登録」「編集」を押せなくする（押し直すと入力が消えるため）
        let dialogOpen = false;
        const mine = generation;
        // この画面が結び付いたノードのworkflow。登録の画面を開く時、送る直前、成功の反映で照合する
        const boundTo = workflowMark();
        // 問い合わせごとの番号。後から出した問い合わせ、選び直し、値の変化があれば古い答えは捨てる
        // （画面の世代だけでは、同じ画面の中の変化を防げない）
        let ticket = 0;

        const selected = () => families.find(f => f.name === select.value) || null;
        const updateButtons = () => {
            const entry = selected();
            const count = entry ? Object.values(entry.prompt_counts || {}).reduce((sum, n) => sum + (Number(n) || 0), 0) : 0;
            edit.disabled = !entry || dialogOpen;
            register.disabled = dialogOpen;
            // promptがあるfamilyは消せない。押せない理由（件数と1件目）を出す
            remove.disabled = !entry || count > 0;
            remove.title = count > 0 ? t("familyInUse", { count, first: entry.first_prompt || "" }) : "";
        };
        const fill = () => {
            const choice = familyChoice(families, shown(), { unregistered: t("unregistered"), matched });
            clear(select);
            for (const o of choice.options) select.appendChild(option(doc, o.value, o.label, o.value === choice.selected));
            select.value = choice.selected;
            updateButtons();
        };
        const refill = () => {
            const asked = shown();
            askedFor = asked;
            const request = ++ticket;
            return loadFamilies([asked]).then(data => {
                if (mine !== generation || request !== ticket || asked !== shown()) return;
                families = data.families;
                structures = data.structures;
                matched = data.matches[asked];
                error.textContent = "";
                fill();
            }).catch(err => {
                if (mine === generation) error.textContent = errorText(err?.data) || String(err?.message || err);
            });
        };
        fill();
        refill();
        refillFamily = refill;
        select.addEventListener("change", () => {
            write(node, "model_family", select.value);
            askedFor = select.value;
            ticket += 1;
            matched = families.some(f => f.name === select.value) ? select.value : null;
            updateButtons();
            // status の family の部分を「手入力、未保存」にする（通信しない。保存と再読込で消える）
            markFamilyEdited(node, t("familyEdited", { value: select.value }));
        });
        syncs.push(() => {
            if (doc.activeElement !== select && askedFor !== shown()) refill();
        });

        // 登録・編集の画面。開く時に一覧を読み直す（構造の選択肢と登録済みの一覧を今の登録にする）。
        // 成功したら閉じ、一覧の変更を開いている全ウインドウへ知らせる
        const closeDialog = () => {
            clear(dialogHolder);
            dialogOpen = false;
            updateButtons();
        };
        const openDialog = async (mode) => {
            if (dialogOpen) return;
            // 一覧を読み直している間も開いている扱いにする。応答の前に押し直すと、後から届いた
            // 応答で先に開いた画面が置き換わり、入力が消えていた
            dialogOpen = true;
            updateButtons();
            await refill();
            if (mine !== generation) return;
            // 画面を描いた後に別のworkflowへ替わっていたら開かない（この画面のノードは前のworkflowのもの）
            if (!originNode(node, boundTo)) { closeDialog(); error.textContent = t("familyWorkflowChanged"); return; }
            const entry = mode === "edit" ? selected() : null;
            if (mode === "edit" && !entry) { closeDialog(); return; }
            clear(dialogHolder);
            const nameInput = mark(el(doc, "input"), "family_name_input");
            nameInput.type = "text";
            nameInput.value = entry ? entry.name : "";
            const structureSelect = mark(el(doc, "select"), "family_structure_select");
            // 照合しない、今のmodelの構造（判定できた時）、ComfyUIのクラス全部（名前順。前に出したものは除く）
            const detected = node.ayaoriFamilySource?.detected?.architecture || null;
            const values = ["", ...(detected ? [detected] : []), ...[...structures].sort().filter(s => s !== detected)];
            const current = entry ? String(entry.structure ?? "") : "";
            if (!values.includes(current)) values.push(current);
            for (const v of values) structureSelect.appendChild(option(doc, v, v === "" ? t("notChecked") : v, v === current));
            structureSelect.value = current;
            const rows = [
                el(doc, "label", { className: "ayaori-sw-row", children: [el(doc, "span", { text: t("familyName") }), nameInput] }),
                el(doc, "label", { className: "ayaori-sw-row", children: [el(doc, "span", { text: t("structure") }), structureSelect] }),
            ];
            let aliasesInput = null;
            if (mode === "edit") {
                aliasesInput = mark(el(doc, "textarea"), "family_aliases_input");
                aliasesInput.value = (entry.aliases || []).join("\n");
                rows.push(el(doc, "label", { className: "ayaori-sw-row", children: [
                    el(doc, "span", { text: t("aliases") }), aliasesInput] }));
            }
            const list = mark(el(doc, "div", { className: "ayaori-sw-items" }), "family_list");
            for (const f of families) {
                list.appendChild(el(doc, "span", { text: `${f.name} (${f.structure || t("notChecked")})` }));
            }
            const dialogError = mark(el(doc, "div", { className: "ayaori-window-error", text: "" }), "family_dialog_error");
            const ok = mark(el(doc, "button", { text: t("ok") }), "family_dialog_ok");
            const cancel = mark(el(doc, "button", { text: t("cancel") }), "family_dialog_cancel");
            const submit = async (confirmSimilar) => {
                const structure = structureSelect.value === "" ? null : structureSelect.value;
                const name = String(nameInput.value || "").trim();
                const url = mode === "edit" ? "/ayaori/model_families/update" : "/ayaori/model_families/register";
                const body = mode === "edit"
                    ? { name: entry.name, new_name: name,
                        aliases: String(aliasesInput.value || "").split("\n").map(s => s.trim()).filter(Boolean), structure }
                    : { name, structure };
                if (confirmSimilar) body.confirm_similar = true;
                // 送る直前に、画面を描いた時のworkflowのままかを確かめる（類似名の確認の後に送り直す時も
                // ここを通る）。別のworkflowを読み込んだ直後で、画面がまだ描き直されていない間に押されても送らない
                if (!originNode(node, boundTo)) {
                    dialogError.textContent = t("familyWorkflowChanged");
                    return;
                }
                let data;
                try {
                    data = await postJson(url, body);
                } catch (err) {
                    dialogError.textContent = String(err?.message || err);
                    return;
                }
                // 登録・変更の成功は、応答を待つ間にウインドウが描き直されても（言語の変更、
                // 対象の切替え等）、操作元のノードと一覧へ反映する。画面の部品（確認、誤りの文、閉じる）だけを世代で守る
                const current = mine === generation;
                if (data?.status === "success") {
                    if (current) closeDialog();
                    // 新しく登録したfamilyを、操作元のSelectorの選択欄で選ぶ（選び直した時と同じく「手入力、未保存」）。
                    // 操作元は画面を描いた時と同じworkflowの時だけ番号で今のgraphから引き直す（originNode）。
                    // 別のworkflowを開いていたら、一覧だけを更新し、欄とstatusには書かない
                    const origin = originNode(node, boundTo);
                    if (mode === "register" && origin) {
                        write(origin, "model_family", name);
                        if (current) askedFor = name;
                        markFamilyEdited(origin, t("familyEdited", { value: name }));
                    }
                    familiesChanged(data.families || []);
                    return;
                }
                if (!current) return;
                if (data?.status === "confirm" && !confirmSimilar) {
                    const similar = (data.similar_to || []).join(t("listJoiner"));
                    if (await ask(doc, t, ok, t("askSimilar", { name, similar }), t("registerAnyway"))) await submit(true);
                    return;
                }
                dialogError.textContent = errorText(data);
            };
            ok.addEventListener("click", () => submit(false));
            cancel.addEventListener("click", closeDialog);
            // 確定のボタンは入力欄のすぐ下。登録済みの一覧はその後
            dialogHolder.appendChild(mark(el(doc, "div", { className: "ayaori-sw-section", children: [
                el(doc, "div", { className: "ayaori-sw-heading", text: mode === "edit" ? t("familyEdit") : t("familyRegister") }),
                ...rows,
                el(doc, "div", { className: "ayaori-sw-bar", children: [ok, cancel] }), dialogError,
                el(doc, "div", { className: "ayaori-sw-heading", text: t("registered") }), list] }), "family_dialog"));
        };
        register.addEventListener("click", () => openDialog("register"));
        edit.addEventListener("click", () => openDialog("edit"));

        remove.addEventListener("click", async () => {
            const entry = selected();
            if (!entry || remove.disabled) return;
            if (!await ask(doc, t, remove, t("askDeleteFamily", { name: entry.name }), t("familyDelete"))) return;
            const data = await postJson("/ayaori/model_families/delete", { name: entry.name });
            // 成功は描き直しの後でも一覧へ反映する。誤りの文だけを世代で守る
            if (data?.status === "success") {
                if (mine === generation) error.textContent = "";
                familiesChanged(data.families || []);
                return;
            }
            if (mine === generation) error.textContent = errorText(data);
        });

        // 同梱の登録を戻す。消えた名前は戻し、使う人が変えた構造は1つずつ確かめてから戻す
        restore.addEventListener("click", async () => {
            let data = await postJson("/ayaori/model_families/restore_bundled", {});
            if (data?.status === "success") familiesChanged(data.families || []);
            if (mine !== generation) return;
            if (data?.status !== "success") { error.textContent = errorText(data); return; }
            error.textContent = "";
            const names = [];
            for (const item of data.structure_differs || []) {
                const question = t("askRestoreStructure", { name: item.name,
                                                            bundled: item.bundled_structure || t("notChecked") });
                if (await ask(doc, t, restore, question, t("restore"))) names.push(item.name);
            }
            if (!names.length || mine !== generation) return;
            data = await postJson("/ayaori/model_families/restore_bundled", { restore_structure: names });
            if (data?.status === "success") { familiesChanged(data.families || []); return; }
            if (mine === generation) error.textContent = errorText(data);
        });

        return el(doc, "div", { children: [
            el(doc, "label", { className: "ayaori-sw-row", children: [fieldLabel(doc, "model_family", "model_family"), select] }),
            el(doc, "div", { className: "ayaori-sw-bar", children: [register, edit, restore, remove] }),
            error, dialogHolder] });
    }

    // promptの区切り。空白も値のうちなので trim しない。空の間は status に案内を出す（refreshSelectorStatus）
    function renderDelimiter(doc, t, node) {
        const input = mark(el(doc, "input"), "delimiter");
        input.type = "text";
        input.value = String(value(node, "delimiter"));
        input.addEventListener("input", () => {
            write(node, "delimiter", input.value);
            refreshSelectorStatus(node);
        });
        syncs.push(() => {
            const current = String(value(node, "delimiter"));
            if (doc.activeElement !== input && input.value !== current) input.value = current;
        });
        // 名前の要素は今の "delimiter_label"（説明は title）
        const label = mark(el(doc, "span", { text: t("promptDelimiter") }), "delimiter_label");
        const help = fieldHelp("delimiter");
        if (help) label.title = help;
        return el(doc, "label", { className: "ayaori-sw-row", children: [label, input] });
    }

    // variantの行（表示だけ）。指紋が未登録なら登録、使う人の登録なら削除を出す
    function renderVariant(doc, t, node) {
        const source = node.ayaoriFamilySource || {};
        const detected = source.detected || {};
        const row = mark(el(doc, "span", {
            text: detected.variant ? t("variantDetected", { name: detected.variant }) : "—" }), "variant_row");
        const error = mark(el(doc, "div", { className: "ayaori-window-error", text: "" }), "variant_error");
        const children = [row];
        const mine = generation;
        if (!detected.variant && detected.fingerprint) {
            const register = mark(el(doc, "button", { text: t("variantRegister") }), "variant_register");
            register.addEventListener("click", async () => {
                const answer = prompt(t("askVariantName"), "");
                if (answer === null || String(answer).trim() === "") return;
                const name = String(answer).trim();
                const data = await postJson("/ayaori/model_variants/register", {
                    ckpt_name: String(value(node, "ckpt_name")), load_type: String(value(node, "load_type") || "checkpoint"),
                    name });
                if (mine !== generation) return;
                if (data?.status !== "success") { error.textContent = errorText(data); return; }
                node.ayaoriFamilySource = { ...source, detected: { ...detected, variant: name }, variant_source: "user" };
                redraw();
            });
            children.push(register);
        }
        if (detected.variant && source.variant_source === "user") {
            const remove = mark(el(doc, "button", { className: "ayaori-danger", text: t("variantDelete") }), "variant_delete");
            remove.addEventListener("click", async () => {
                if (!await ask(doc, t, remove, t("askDeleteVariant", { name: detected.variant }), t("variantDelete"))) return;
                const data = await postJson("/ayaori/model_variants/delete",
                                            { structure: detected.architecture, name: detected.variant });
                if (mine !== generation) return;
                if (data?.status !== "success") { error.textContent = errorText(data); return; }
                node.ayaoriFamilySource = { ...source, detected: { ...detected, variant: null }, variant_source: null };
                redraw();
            });
            children.push(remove);
        }
        return el(doc, "div", { children: [
            el(doc, "div", { className: "ayaori-sw-row", children: [fieldLabel(doc, "variant", t("variant")),
                el(doc, "div", { className: "ayaori-sw-bar", children }) ] }),
            error] });
    }

    function renderClassification(doc, t, node) {
        const parts = [];
        if (findWidget(node, "model_family")) parts.push(renderFamily(doc, t, node));
        if (findWidget(node, "delimiter")) parts.push(renderDelimiter(doc, t, node));
        parts.push(renderVariant(doc, t, node));
        return parts;
    }

    // ── 孤立profileの検索と削除 ──
    // 一覧の欄はノードのwidgetに何も書かない。消した後、消したprofileを読んでいたSelectorと、
    // そこへ線で直接つながるManagerの表示だけを空にする

    // 応答の英語の文をそのまま出す
    const answerText = (data) => String(data?.error ?? data?.message ?? "error");

    // ckpt_name から拡張子を除いた相対path（区切りは "/"）
    function modelStem(value) {
        const text = String(value ?? "").replace(/\\/g, "/");
        const dot = text.lastIndexOf(".");
        return dot > text.lastIndexOf("/") ? text.slice(0, dot) : text;
    }

    function clearDeletedProfiles(names) {
        const g = graph();
        const stems = new Set(names.map(name => name.slice(0, -PROFILE_SUFFIX.length)));
        for (const selector of g?.nodes || []) {
            if (selector.type !== "AyaoriProfileSelector") continue;
            if (!stems.has(modelStem(findWidget(selector, "ckpt_name")?.value))) continue;
            selector.ayaoriStatusBase = "";
            selector.ayaoriStatusNotices = [];
            const status = findWidget(selector, "display_status");
            if (status) {
                status.value = "";
                if (status.inputEl) status.inputEl.value = "";
            }
            const slot = (selector.outputs || []).findIndex(o => o.name === "ayaori_profile_config");
            for (const id of selector.outputs?.[slot]?.links || []) {
                const link = g.getLink ? g.getLink(id) : g.links?.[id];
                const manager = link ? g.getNodeById(link.target_id) : null;
                if (manager?.type !== "AyaoriControlCenter") continue;
                const info = findWidget(manager, "display_info");
                if (info) info.value = "";
                // Selectorの読込のpreviewはManagerのstatusにも「⚠️ Preview: <profileのfile名>」を書く。
                // 実行の後の文も消したprofileから作った結果なので、値に関係なく空にする（入力元と接続図の行は別に持つので残る）
                const managerStatus = findWidget(manager, "display_status");
                if (managerStatus) {
                    managerStatus.value = "";
                    if (managerStatus.inputEl) managerStatus.inputEl.value = "";
                }
            }
        }
    }

    // 欄の状態はウインドウが持つ。再描画（tabや言語の切替）では描き直すだけで、一覧を取り直さない。
    // 結果は中身で持ち、描く時の言語で文にする。ウインドウを閉じたら初めから（release）
    const freshOrphanState = () => ({ open: false, data: null, checked: new Set(), result: null });
    let orphanState = freshOrphanState();
    let orphanFill = null;   // 最後に描いた欄を中身で描き直す
    const orphanKey = item => `${item.root}\u0000${item.name}`;

    function orphanResultText(t, result) {
        if (!result.ok) return result.text;
        const lines = [t("orphanResult", { deleted: result.deleted })];
        for (const entry of result.entries) {
            lines.push(t("orphanKept", { label: entry.label, reason: t(`orphanReason_${entry.reason}`) }));
        }
        return lines.join("\n");
    }

    async function searchOrphans() {
        const state = orphanState;
        let data;
        try {
            data = await requestJson("/ayaori/orphan_profiles");
        } catch (err) {
            data = { status: "error", message: String(err) };
        }
        // 待つ間にウインドウを閉じた（状態を作り直した）なら、古い応答は捨てる
        if (state !== orphanState) return;
        state.data = data;
        state.open = true;
        state.checked = new Set();
        orphanFill?.();
    }

    async function deleteOrphans(doc, t, deleteButton) {
        const items = orphanState.data?.status === "success" ? (orphanState.data.items || []) : [];
        const chosen = items.filter(item => orphanState.checked.has(orphanKey(item)));
        if (!chosen.length) return;
        if (!await ask(doc, t, deleteButton, t("orphanConfirm", { n: chosen.length }), t("orphanDeleteOk"))) return;
        const state = orphanState;
        let answer;
        try {
            answer = await postJson("/ayaori/delete_orphan_profiles",
                                    { items: chosen.map(item => ({ root: item.root, name: item.name })) });
        } catch (err) {
            answer = { status: "error", message: String(err) };
        }
        // 消した後の表示を空にする処理はウインドウを閉じていても行う（fileはもう消えている）
        if (answer?.status !== "success") {
            if (state !== orphanState) return;
            state.result = { ok: false, text: answerText(answer) };
            orphanFill?.();
            return;
        }
        const deleted = answer.deleted || [];
        clearDeletedProfiles(deleted.flatMap(label => items.filter(i => i.label === label).map(i => i.name)));
        if (state !== orphanState) return;
        state.result = { ok: true, deleted: deleted.length, entries: [...(answer.kept || []), ...(answer.failed || [])] };
        await searchOrphans();
    }

    function renderOrphanSearch(doc, t) {
        const orphanBox = mark(el(doc, "div", { className: "ayaori-sw-orphans" }), "orphan_box");
        // 読込・保存とは意味合いが違うので右端へ離す。色は普通
        const findButton = mark(el(doc, "button", { text: t("findOrphans") }), "orphan_find");
        findButton.style.marginLeft = "auto";
        findButton.addEventListener("click", () => {
            orphanState.result = null;
            // ほかのprofileからコピーの欄とは同時に開かない
            if (copyState.open) { copyState.open = false; copyFill?.(); }
            searchOrphans();
        });

        function fill() {
            clear(orphanBox);
            orphanBox.hidden = !orphanState.open;
            if (!orphanState.open) return;
            const data = orphanState.data;
            const ok = data?.status === "success";
            const items = ok ? (data.items || []) : [];
            const deleteButton = mark(el(doc, "button", { text: t("orphanDelete") }), "orphan_delete");
            const anyChecked = () => items.some(item => orphanState.checked.has(orphanKey(item)));
            deleteButton.disabled = !anyChecked();
            deleteButton.addEventListener("click", () => deleteOrphans(doc, t, deleteButton));
            const closeButton = mark(el(doc, "button", { text: t("close") }), "orphan_close");
            closeButton.addEventListener("click", () => {
                orphanState.open = false;
                fill();
            });
            if (!ok) {
                orphanBox.appendChild(mark(el(doc, "div", { text: answerText(data) }), "orphan_error"));
            } else if (!items.length) {
                orphanBox.appendChild(mark(el(doc, "div", { text: t("orphanNone") }), "orphan_none"));
            } else {
                orphanBox.appendChild(mark(el(doc, "div", { text: t("orphanCount", { n: items.length }) }), "orphan_count"));
                const list = el(doc, "div", { className: "ayaori-sw-items" });
                for (const item of items) {
                    const check = mark(el(doc, "input"), "orphan_check");
                    check.type = "checkbox";
                    check.checked = orphanState.checked.has(orphanKey(item));
                    check.addEventListener("change", () => {
                        if (check.checked) orphanState.checked.add(orphanKey(item));
                        else orphanState.checked.delete(orphanKey(item));
                        deleteButton.disabled = !anyChecked();
                    });
                    list.appendChild(mark(el(doc, "label", { className: "ayaori-sw-orphan-row",
                        children: [check, el(doc, "span", { text: ` ${item.label}` })] }), "orphan_item"));
                }
                orphanBox.appendChild(list);
            }
            if (ok && data.skipped) {
                orphanBox.appendChild(mark(el(doc, "div", { text: t("orphanSkipped", { n: data.skipped }) }), "orphan_skipped"));
            }
            orphanBox.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [deleteButton, closeButton] }));
            if (orphanState.result) {
                orphanBox.appendChild(mark(el(doc, "div", { text: orphanResultText(t, orphanState.result) }), "orphan_result"));
            }
        }

        orphanFill = fill;
        fill();
        return { findButton, orphanBox };
    }

    // ── ほかのprofileからコピー ──

    // 欄の状態はウインドウが持つ（孤立profileの検索と同じ。閉じたら初めから）。kind は欄に出す物:
    // "need"（familyを選ぶ案内）、"wait"（一覧の応答待ち）、"error"（一覧の失敗）、"list"（一覧）。
    // requestedFor は一覧の要求を出した時の対象、listedFor は一覧を出した時の対象。コピーはこれと今の対象が
    // 同じ時だけ行う。copyNumber は確定したコピーの番号。続けてコピーした時に、最後のコピーの応答だけを当てるために使う
    const freshCopyState = () => ({ open: false, kind: null, data: null, error: "", selected: null, filter: "",
                                    copyError: "", requestedFor: null, listedFor: null, copyNumber: 0 });
    let copyState = freshCopyState();
    let copyFill = null;
    const familyOf = node => String(value(node, "model_family") || "").trim();
    // 応答を待つ間に、workflow・ノードの実体・model・model family・読込の番号のどれかが変わったら、
    // 遅れて届いた応答を当てない（プリセットの読込と同じ確かめ方に model family を足した）。
    // ノードそのものも覚えて比べる。model・family・読込の番号が同じ別の Selector と区別するため
    const copyTarget = (node, bound) => ({ node, bound, ckpt: value(node, "ckpt_name"), family: familyOf(node),
                                           loadNumber: node.ayaoriLoadNumber || 0 });
    const sameCopyTarget = (node, sent) => node === sent.node && originNode(node, sent.bound) === node
        && value(node, "ckpt_name") === sent.ckpt && familyOf(node) === sent.family
        && (node.ayaoriLoadNumber || 0) === sent.loadNumber;

    async function searchCopies(node, bound) {
        const state = copyState;
        Object.assign(state, { open: true, kind: "wait", data: null, error: "", selected: null, copyError: "",
                               requestedFor: null, listedFor: null });
        if (orphanState.open) { orphanState.open = false; orphanFill?.(); }
        const sent = copyTarget(node, bound);
        state.requestedFor = sent;
        // family が決まっていない時は一覧を取りに行かない。登録に無い名前は backend の答えで同じ案内にする
        if (!sent.family || sent.family.toLowerCase() === "unknown") { state.kind = "need"; copyFill?.(); return; }
        copyFill?.();
        let data;
        try {
            data = await requestJson(`/ayaori/list_profiles?model_family=${encodeURIComponent(sent.family)}`);
        } catch (err) {
            data = { status: "error", message: String(err) };
        }
        if (state !== copyState) return;
        // 送った後に対象が変わった一覧は出さない（今のmodelやfamilyの一覧ではないため）。欄を閉じ、押し直してもらう
        if (!sameCopyTarget(node, sent)) { state.open = false; copyFill?.(); return; }
        if (data?.error_kind === "unsupported_model_family") state.kind = "need";
        else if (data?.status !== "success") { state.kind = "error"; state.error = answerText(data); }
        else { state.kind = "list"; state.data = data; state.listedFor = sent; }
        copyFill?.();
    }

    async function copySelected(doc, t, node, applyButton) {
        const state = copyState;
        const model = state.selected;
        if (!model || !state.listedFor) return;
        // 一覧は開いた時の model と family で作ったので、どちらかが変わっていたら（読み直しを含む）確認を出さずに止める。
        // 今の model 自身が一覧に残ったままコピーされ、未保存の値が保存済みの値で上書きされないように
        if (!sameCopyTarget(node, state.listedFor)) {
            state.copyError = t("copyListChanged");
            copyFill?.();
            return;
        }
        // 未保存の編集を上書きするので確かめる（既定はキャンセル）
        if (!await ask(doc, t, applyButton, t("copyConfirm", { model }), t("copyOk"))) return;
        if (state !== copyState) return;
        // 確認を出している間はいくらでも待てるので、その間に対象が変わっていないかを確定の時にも確かめる
        if (!sameCopyTarget(node, state.listedFor)) {
            state.copyError = t("copyListChanged");
            copyFill?.();
            return;
        }
        const sent = copyTarget(node, state.listedFor.bound);
        const number = ++state.copyNumber;
        let data;
        try {
            data = await requestJson(`/ayaori/read_profile?ckpt_name=${encodeURIComponent(model)}`
                                     + `&model_family=${encodeURIComponent(sent.family)}`);
        } catch (err) {
            data = { status: "error", message: String(err) };
        }
        if (state !== copyState) return;
        // 後から確定したコピーがあれば、この応答は当てない（後のコピーの値を前の値で戻さないため）
        if (number !== state.copyNumber) return;
        // 照合は応答の成否より前に行う。古い応答は欄・status・previewのどれも変えない
        if (!sameCopyTarget(node, sent)) { state.copyError = t("copyTargetChanged"); copyFill?.(); return; }
        if (data?.status !== "success" || !data.data) { state.copyError = answerText(data); copyFill?.(); return; }
        state.copyError = "";
        applyCopiedProfile(node, model, data.data);
        copyFill?.();
        runSyncs();
    }

    function renderCopySearch(doc, t, node, bound) {
        // 枠と行の見た目は孤立profileの検索の欄と同じ。行はプリセットの一覧と同じ選び方
        const box = mark(el(doc, "div", { className: "ayaori-sw-orphans" }), "copy_box");
        const findButton = mark(el(doc, "button", { text: t("copyFind") }), "copy_find");
        findButton.addEventListener("click", () => searchCopies(node, bound));

        function fill() {
            clear(box);
            const state = copyState;
            box.hidden = !state.open;
            if (!state.open) return;
            const applyButton = mark(el(doc, "button", { text: t("copyApply") }), "copy_apply");
            applyButton.disabled = !state.selected;
            applyButton.addEventListener("click", () => copySelected(doc, t, node, applyButton));
            const closeButton = mark(el(doc, "button", { text: t("close") }), "copy_close");
            closeButton.addEventListener("click", () => {
                state.open = false;
                fill();
            });
            if (state.kind === "need") {
                box.appendChild(mark(el(doc, "div", { text: t("copyNeedFamily") }), "copy_need_family"));
            } else if (state.kind === "error") {
                box.appendChild(mark(el(doc, "div", { text: state.error }), "copy_error"));
            } else if (state.kind === "list") {
                // 今のmodelはコピー元にならないので出さない
                const items = (state.data.items || []).filter(item => item !== state.listedFor.ckpt);
                const filter = mark(el(doc, "input"), "copy_filter");
                filter.type = "text";
                filter.placeholder = t("copyFilter");
                filter.value = state.filter;
                box.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [filter] }));
                if (!items.length) box.appendChild(mark(el(doc, "div", { text: t("copyNone") }), "copy_none"));
                const list = el(doc, "div", { className: "ayaori-sw-items" });
                const rows = [];
                const showSelected = () => {
                    for (const row of rows) {
                        const chosen = row.getAttribute("data-ckpt") === state.selected;
                        row.className = chosen ? "ayaori-sw-item ayaori-selected" : "ayaori-sw-item";
                        row.setAttribute("data-selected", chosen ? "true" : "false");
                    }
                    applyButton.disabled = !state.selected;
                };
                for (const item of items) {
                    const row = mark(el(doc, "div", { className: "ayaori-sw-item", text: item }), "copy_item");
                    row.setAttribute("data-ckpt", item);
                    row.addEventListener("click", () => {
                        state.selected = item;
                        showSelected();
                    });
                    rows.push(row);
                    list.appendChild(row);
                }
                // 名前に入力した文字を含む行だけを出す（大文字・小文字は区別しない）
                const applyFilter = () => {
                    state.filter = filter.value;
                    const key = state.filter.toLowerCase();
                    for (const row of rows) row.hidden = key !== "" && !row.getAttribute("data-ckpt").toLowerCase().includes(key);
                };
                filter.addEventListener("input", applyFilter);
                showSelected();
                applyFilter();
                if (items.length) box.appendChild(list);
                if (state.data.skipped) {
                    box.appendChild(mark(el(doc, "div", { text: t("copySkipped", { n: state.data.skipped }) }), "copy_skipped"));
                }
                if (state.copyError) box.appendChild(mark(el(doc, "div", { text: state.copyError }), "copy_error"));
            }
            box.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [applyButton, closeButton] }));
        }

        copyFill = fill;
        fill();
        return { copyButton: findButton, copyBox: box };
    }

    function renderProfileTab(doc, t, body, node) {
        const saveButton = mark(el(doc, "button", { text: t("save") }), "save_profile");
        saveButton.addEventListener("click", async () => {
            await saveSelectorProfile(node);
            runSyncs();
        });
        const reloadButton = mark(el(doc, "button", { text: t("reload") }), "reload_profile");
        reloadButton.addEventListener("click", async () => {
            await loadSelectorProfile(node);
            runSyncs();
        });
        const { findButton, orphanBox } = renderOrphanSearch(doc, t);
        const { copyButton, copyBox } = renderCopySearch(doc, t, node, workflowMark());
        body.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [saveButton, reloadButton, copyButton, findButton] }));
        body.appendChild(orphanBox);
        body.appendChild(copyBox);
        body.appendChild(renderStatus(doc, t, node));
        body.appendChild(renderThumbnail(doc, node));
        body.appendChild(renderSetSelect(doc, t, node));
        for (const [heading, names] of SECTIONS) {
            const present = names.filter(name => findWidget(node, name));
            const leading = heading === "classification" ? renderClassification(doc, t, node) : [];
            if (!present.length && !leading.length) continue;
            body.appendChild(el(doc, "div", { className: "ayaori-sw-section", children: [
                el(doc, "div", { className: "ayaori-sw-heading", text: t(heading) }),
                ...leading, ...present.map(name => renderField(doc, t, node, name))] }));
        }
    }

    // ── プリセットtab ──

    function renderPresetTab(doc, t, body, node) {
        const error = mark(el(doc, "div", { className: "ayaori-window-error", text: "" }), "preset_error");
        const showError = (data) => { error.textContent = apiErrorText(data); };
        // このタブが結び付いたノードのworkflow。「プロファイルへ読み込む」の送る前と応答で照合する
        const boundTo = workflowMark();
        const currentSet = () => String(value(node, "preset_set") || DEFAULT_SET);
        const isDefault = currentSet() === DEFAULT_SET;

        const addSet = mark(el(doc, "button", { text: t("addSet") }), "set_add");
        addSet.addEventListener("click", async () => {
            const name = prompt(t("askSetName"), "");
            if (name === null || String(name).trim() === "") return;
            const data = await postJson("/ayaori/create_preset_set", { name: String(name).trim() });
            if (data.status !== "success") { showError(data); return; }
            redraw();
        });
        const renameSet = mark(el(doc, "button", { text: t("renameSet") }), "set_rename");
        // 集ごとの削除は、集の行の右端に他のボタンと離して置き、赤系にする（個々の削除と取り違えないため）
        const deleteSet = mark(el(doc, "button", { className: "ayaori-danger", text: t("deleteSet") }), "set_delete");
        deleteSet.style.marginLeft = "auto";
        // default は名前の変更と削除ができない
        renameSet.disabled = isDefault;
        deleteSet.disabled = isDefault;
        renameSet.addEventListener("click", async () => {
            const oldName = currentSet();
            if (oldName === DEFAULT_SET) return;
            const name = prompt(t("askRenameSet", { name: oldName }), oldName);
            if (name === null || String(name).trim() === "" || String(name).trim() === oldName) return;
            const newName = String(name).trim();
            const data = await postJson("/ayaori/rename_preset_set", { old_name: oldName, new_name: newName });
            if (data.status !== "success") { showError(data); return; }
            write(node, "preset_set", newName);
            refreshSelectorStatus(node);
            redraw();
        });
        deleteSet.addEventListener("click", async () => {
            const name = currentSet();
            if (name === DEFAULT_SET) return;
            if (!confirm(deleteSetQuestion(t, name, patterns))) return;
            const data = await postJson("/ayaori/delete_preset_set", { name });
            if (data.status !== "success") { showError(data); return; }
            write(node, "preset_set", DEFAULT_SET);
            refreshSelectorStatus(node);
            redraw();
        });

        const items = el(doc, "div", { className: "ayaori-sw-items" });
        let patterns = [];
        const drawItems = () => {
            while (items.firstChild) items.removeChild(items.firstChild);
            if (!patterns.includes(selectedPattern)) selectedPattern = null;
            if (patterns.length === 0) {
                items.appendChild(el(doc, "span", { className: "ayaori-sw-empty", text: t("noPatterns") }));
                return;
            }
            for (const pattern of patterns) {
                // 一覧の項目は button にしない（共通のボタンのCSSが掛かり、選んだ項目が見分けにくかった）。
                // 選んだ項目は青の背景（STYLE の .ayaori-sw-item[data-selected=true]）。キーボードでも選べるようにする
                const item = mark(el(doc, "div", { className: "ayaori-sw-item", text: pattern }), "preset_item");
                item.setAttribute("role", "option");
                item.tabIndex = 0;
                item.setAttribute("data-pattern", pattern);
                item.setAttribute("data-selected", pattern === selectedPattern ? "true" : "false");
                const choose = () => {
                    selectedPattern = pattern;
                    drawItems();
                };
                item.addEventListener("click", choose);
                item.addEventListener("keydown", event => {
                    if (event.key !== "Enter" && event.key !== " ") return;
                    event.preventDefault?.();
                    choose();
                });
                items.appendChild(item);
            }
        };
        const mine = generation;
        const refreshItems = async () => {
            const data = await requestJson(`/ayaori/list_presets?preset_set=${encodeURIComponent(currentSet())}`);
            if (mine !== generation) return;
            if (data.status === "success" && Array.isArray(data.presets)) {
                patterns = data.presets;
            } else {
                patterns = [];
                showError(data);
            }
            drawItems();
        };
        drawItems();
        refreshItems().catch(err => { error.textContent = String(err?.message || err); });

        const requireSelection = () => {
            if (selectedPattern) return selectedPattern;
            error.textContent = t("selectPattern");
            return null;
        };
        const loadPreset = mark(el(doc, "button", { text: t("loadPreset") }), "preset_load");
        loadPreset.addEventListener("click", async () => {
            const pattern = requireSelection();
            if (!pattern) return;
            // 未保存の編集を黙って失わないよう、上書きの前に確かめる
            // タブを描いた時（boundTo）のworkflowで、このタブのノードの実体が今のgraphに
            // ある時だけ操作する。workflowの切替えの直後、タブが描き直される前の古いタブから押すと、同じ番号・同じ種類の
            // 別のSelectorがありうるので、送らずに開き直しを求める（確認の前に止め、無駄に確認させない）
            if (originNode(node, boundTo) !== node) { error.textContent = t("presetWindowStale"); return; }
            if (!confirm(t("askLoadPreset", { name: pattern }))) return;
            const set = currentSet();
            // 応答を待つ間にmodelが替わる・読み込み直される・別のworkflowが開かれる・ノードが
            // 作り直されると、遅れて届いたpresetが今のmodelの欄や別のノードを上書きする。送る時の ckpt_name と読込の番号を
            // 覚え、届いた時に、同じノードの実体が同じworkflowにあり、両方が変わっていない時だけ当てる（profileの保存の応答と
            // 同じ確かめ方。古い応答は欄・status・previewのどれも変えない）。照合は応答の成否より前に行う
            const sentFrom = { ckpt: value(node, "ckpt_name"), loadNumber: node.ayaoriLoadNumber || 0 };
            const data = await requestJson(`/ayaori/load_preset_by_name?preset_name=${encodeURIComponent(pattern)}`
                                           + `&preset_set=${encodeURIComponent(set)}`);
            if (originNode(node, boundTo) !== node || value(node, "ckpt_name") !== sentFrom.ckpt
                || (node.ayaoriLoadNumber || 0) !== sentFrom.loadNumber) {
                error.textContent = t("presetTargetChanged");
                return;
            }
            if (data.status !== "success" || !data.data) { showError(data); return; }
            applyPresetToSelector(node, set, pattern, data.data);
            error.textContent = "";
            runSyncs();
        });
        const renamePreset = mark(el(doc, "button", { text: t("renamePreset") }), "preset_rename");
        renamePreset.addEventListener("click", async () => {
            const pattern = requireSelection();
            if (!pattern) return;
            const name = prompt(t("askRenamePreset", { name: pattern }), pattern);
            if (name === null || String(name).trim() === "" || String(name).trim() === pattern) return;
            const newName = String(name).trim();
            const data = await postJson("/ayaori/rename_preset",
                                        { old_name: pattern, new_name: newName, preset_set: currentSet() });
            if (data.status !== "success") { showError(data); return; }
            selectedPattern = newName;
            error.textContent = "";
            await refreshItems();
        });
        // 個々の削除も行の右端に離して置き、赤系にする（実機で、名前の変更の真横にあり押し間違えそうだった）
        const deletePreset = mark(el(doc, "button", { className: "ayaori-danger", text: t("deletePreset") }), "preset_delete");
        deletePreset.style.marginLeft = "auto";
        deletePreset.addEventListener("click", async () => {
            const pattern = requireSelection();
            if (!pattern) return;
            if (!confirm(t("askDeletePreset", { name: pattern }))) return;
            const data = await postJson("/ayaori/delete_preset", { pattern, preset_set: currentSet() });
            if (data.status !== "success") { showError(data); return; }
            selectedPattern = null;
            error.textContent = "";
            await refreshItems();
        });

        const patternInput = mark(el(doc, "input"), "preset_pattern_input");
        patternInput.type = "text";
        const savePreset = mark(el(doc, "button", { text: t("savePreset") }), "preset_save");
        savePreset.addEventListener("click", async () => {
            const pattern = String(patternInput.value || "").trim();
            if (!pattern) { error.textContent = t("enterPattern"); return; }
            if (patterns.includes(pattern) && !confirm(t("askOverwrite", { name: pattern }))) return;
            const body = { ...selectorPayload(node), pattern, preset_set: currentSet() };
            const data = await postJson("/ayaori/save_preset", body);
            if (data.status !== "success") { showError(data); return; }
            error.textContent = "";
            await refreshItems();
        });

        body.appendChild(renderSetSelect(doc, t, node, () => {
            selectedPattern = null;
            redraw();
        }, deleteSet));
        body.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [addSet, renameSet] }));
        body.appendChild(el(doc, "div", { className: "ayaori-sw-heading", text: t("patterns") }));
        body.appendChild(items);
        body.appendChild(el(doc, "div", { className: "ayaori-sw-bar", children: [loadPreset, renamePreset, deletePreset] }));
        // 保存の段は削除の段と離し、細い線で区切る（実機で、削除の段と詰まって見えた）
        const saveRow = el(doc, "div", { className: "ayaori-sw-bar ayaori-sw-save-row", children: [
            el(doc, "span", { text: t("patternLabel") }), patternInput, savePreset] });
        saveRow.setAttribute("data-ayaori", "preset_save_row");
        body.appendChild(saveRow);
        body.appendChild(error);
        body.appendChild(renderStatus(doc, t, node));
    }

    function render(body, { doc, t, target, language }) {
        currentLanguage = language || "en";
        stopTimer();
        cancelAsks();
        syncs = [];
        refillFamily = null;
        generation += 1;
        // 描き直した時（対象の切替え・tab・言語）に、一覧を開いた時か一覧の要求を出した時と対象が違えば、
        // ほかのprofileからコピーの欄の状態を初めからにする。別の Selector へ前の一覧を持ち越すと、その Selector の
        // model 自身がコピー元に残るため。状態を作り直すので、前の対象の一覧やコピー元の応答が遅れて届いても当てない。
        // どの tab を描く時も、対象が無くなった時も同じにするため、tab に分かれる前に行う。
        // 描き直さずに対象が変わった時は、コピーを押した時と確定した時の照合で止めて文を出す
        const heldFor = copyState.listedFor || copyState.requestedFor;
        if (heldFor && !(target && sameCopyTarget(target, heldFor))) copyState = freshCopyState();
        if (!target) {
            body.appendChild(mark(el(doc, "p", { text: t("noNode") }), "no_target"));
            return;
        }
        const profileTab = mark(el(doc, "button", {
            className: `ayaori-sw-tab${tab === "profile" ? " ayaori-active" : ""}`, text: t("tabProfile") }), "tab_profile");
        const presetTab = mark(el(doc, "button", {
            className: `ayaori-sw-tab${tab === "preset" ? " ayaori-active" : ""}`, text: t("tabPreset") }), "tab_preset");
        profileTab.addEventListener("click", () => { tab = "profile"; redraw(); });
        presetTab.addEventListener("click", () => { tab = "preset"; redraw(); });
        body.appendChild(el(doc, "div", { className: "ayaori-sw-tabs", children: [profileTab, presetTab] }));
        if (tab === "preset") renderPresetTab(doc, t, body, target);
        else renderProfileTab(doc, t, body, target);
        syncTimer = deps.setInterval(() => {
            if (!body.isConnected) {
                stopTimer();
                return;
            }
            runSyncs();
        }, SYNC_MS);
    }

    function open(node) {
        ensureStyle(document);
        if (!panel) {
            panel = createWindow({
                nodeType: "AyaoriProfileSelector",
                displayName: "Ayaori Profile Selector",
                dictionary: DICTIONARY,
                titleKey: "title",
                getGraph: graph,
                getCanvas: canvas,
                getComfyLocale: () => deps.getComfyLocale?.() ?? null,
                render,
                width: 640,
                // Closed by its header button too, so release there
                onClose: release,
                // 見出しの下の段のHelp。設定ウインドウの横に開く
                onHelp: deps.openHelp ? (node, rect) => deps.openHelp(node, { besideRect: rect }) : undefined,
            });
        }
        panel.open(node);
    }

    // 閉じたウインドウは、欄の同期（対象ノードと欄を抱える）を持たない
    function release() {
        stopTimer();
        cancelAsks();
        syncs = [];
        refillFamily = null;
        generation += 1;
        orphanState = freshOrphanState();
        orphanFill = null;
        copyState = freshCopyState();
        copyFill = null;
    }

    function close() {
        release();
        panel?.close();
    }

    return {
        open,
        close,
        sync: runSyncs,
        isOpen: () => Boolean(panel && panel.isOpen()),
    };
}
