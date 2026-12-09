"""エラー文の言語と、よく当たるエラー文の4言語の辞書。

言語は実行中のuserの`comfy.settings.json`にある
Ayaoriの言語の設定（`Ayaori.Language`）で決める。`auto`、値が無い、不正な時は
同じfileの`Comfy.Locale`から決め、それも決まらなければ英語とする。言語の決定と辞書を
引く処理は例外を出さない（エラーを出す途中で別の例外に化けないため）。

`Comfy.Locale`から言語への対応は`web/js/ui/window/i18n.js`と同じ。
"""
import json
import os

SETTING_ID = "Ayaori.Language"
LANGUAGES = ("en", "ja", "zh-CN", "zh-TW")
_SETTINGS_FILE = "comfy.settings.json"
_LOCALE_ID = "Comfy.Locale"

# 文の鍵 -> code、ノードの表示名、言語ごとの文。文の中の`{名前}`はtext()の引数で置き換える。
# 文そのものにはcodeを書かない（text()が末尾に付ける）
MESSAGES = {
    "lazy_switch_3x3_group_missing": {
        "code": "lazy_switch_input_missing",
        "node": "Ayaori Lazy Switch 3x3",
        "en": "Ayaori Lazy Switch 3x3: group {group} needs an input on {input}. Connect an input to {input}.",
        "ja": "Ayaori Lazy Switch 3x3: グループ{group}の {input} に入力がありません。{input} に線をつないでください。",
        "zh-CN": "Ayaori Lazy Switch 3x3: 第{group}组的 {input} 没有输入。请将线连接到 {input}。",
        "zh-TW": "Ayaori Lazy Switch 3x3: 第{group}組的 {input} 沒有輸入。請將線連接到 {input}。",
    },
    "lazy_switch_3x3_group3_missing": {
        "code": "lazy_switch_input_missing",
        "node": "Ayaori Lazy Switch 3x3",
        "en": "Ayaori Lazy Switch 3x3: group 3 is used but g3_in1 has no input. "
              "Connect an input to g3_in1, or disconnect the other group 3 inputs.",
        "ja": "Ayaori Lazy Switch 3x3: グループ3を使っていますが、g3_in1 に入力がありません。"
              "g3_in1 に線をつなぐか、グループ3の他の線を外してください。",
        "zh-CN": "Ayaori Lazy Switch 3x3: 正在使用第3组，但 g3_in1 没有输入。请将线连接到 g3_in1，或断开第3组的其他连线。",
        "zh-TW": "Ayaori Lazy Switch 3x3: 正在使用第3組，但 g3_in1 沒有輸入。請將線連接到 g3_in1，或斷開第3組的其他連線。",
    },
    "lazy_switch_2x3_group_missing": {
        "code": "lazy_switch_input_missing",
        "node": "Ayaori Lazy Switch 2x3",
        "en": "Ayaori Lazy Switch 2x3: the {group} group needs an input on {input}. Connect an input to {input}.",
        "ja": "Ayaori Lazy Switch 2x3: {group} のグループの {input} に入力がありません。{input} に線をつないでください。",
        "zh-CN": "Ayaori Lazy Switch 2x3: {group} 组的 {input} 没有输入。请将线连接到 {input}。",
        "zh-TW": "Ayaori Lazy Switch 2x3: {group} 組的 {input} 沒有輸入。請將線連接到 {input}。",
    },
    # {details} は server_section_error() が組む行（改行で区切る）
    "server_invalid_section_name": {
        "code": "invalid_section_name",
        "node": "Ayaori Prompt Server",
        "en": "Ayaori Prompt Server: {details}",
        "ja": "Ayaori Prompt Server: {details}",
        "zh-CN": "Ayaori Prompt Server: {details}",
        "zh-TW": "Ayaori Prompt Server: {details}",
    },
    "server_text_outside_section": {
        "code": "text_outside_section",
        "node": "Ayaori Prompt Server",
        "en": "Ayaori Prompt Server: {details}",
        "ja": "Ayaori Prompt Server: {details}",
        "zh-CN": "Ayaori Prompt Server: {details}",
        "zh-TW": "Ayaori Prompt Server: {details}",
    },
    "server_stray_close_in_plain": {
        "code": "stray_close_in_plain",
        "node": "Ayaori Prompt Server",
        "en": "Ayaori Prompt Server: the prompt has a [/] with no matching opening. "
              "To use section syntax, wrap the whole prompt in [section]: and [/].",
        "ja": "Ayaori Prompt Server: promptに、対応する開始の無い [/] があります。"
              "section構文を使う時は、全体を [section]: と [/] で囲んでください。",
        "zh-CN": "Ayaori Prompt Server: prompt中有一个没有对应开始标记的 [/]。"
                 "使用section语法时，请用 [section]: 与 [/] 包住整个prompt。",
        "zh-TW": "Ayaori Prompt Server: prompt中有一個沒有對應開始標記的 [/]。"
                 "使用section語法時，請用 [section]: 與 [/] 包住整個prompt。",
    },
    "server_invalid_section_frame": {
        "code": "invalid_section_frame",
        "node": "Ayaori Prompt Server",
        "en": "Ayaori Prompt Server: the [section]: wrapper is not written correctly. "
              "Put [section]: at the start and [/] at the end, with nothing outside them.",
        "ja": "Ayaori Prompt Server: [section]: の囲みが正しくありません。"
              "先頭に [section]: 、最後に [/] を置き、その外には何も書かないでください。",
        "zh-CN": "Ayaori Prompt Server: [section]: 的包围写法不正确。"
                 "请在开头放 [section]: ，在最后放 [/]，并且不要在其外写任何内容。",
        "zh-TW": "Ayaori Prompt Server: [section]: 的包圍寫法不正確。"
                 "請在開頭放 [section]: ，在最後放 [/]，並且不要在其外寫任何內容。",
    },
    "server_invalid_section_frame_prompt_input": {
        "code": "invalid_section_frame",
        "node": "Ayaori Prompt Server",
        "en": "Ayaori Prompt Server: the [section]: wrapper in prompt_input is not written correctly. "
              "Put [section]: at the start and [/] at the end, with nothing outside them. "
              "Fix it in the node that sends prompt_input.",
        "ja": "Ayaori Prompt Server: prompt_input の [section]: の囲みが正しくありません。"
              "先頭に [section]: 、最後に [/] を置き、その外には何も書かないでください。"
              "prompt_input へ文を送っているノードで直してください。",
        "zh-CN": "Ayaori Prompt Server: prompt_input 中 [section]: 的包围写法不正确。"
                 "请在开头放 [section]: ，在最后放 [/]，并且不要在其外写任何内容。"
                 "请在向 prompt_input 发送文字的节点中修改。",
        "zh-TW": "Ayaori Prompt Server: prompt_input 中 [section]: 的包圍寫法不正確。"
                 "請在開頭放 [section]: ，在最後放 [/]，並且不要在其外寫任何內容。"
                 "請在向 prompt_input 傳送文字的節點中修改。",
    },
    "size_selector_latent_image_missing": {
        "code": "latent_image_missing",
        "node": "Ayaori Size Selector",
        "en": "Ayaori Size Selector: latent_type is latent_from_image, but no image is connected. "
              "Connect an image, or switch latent_type to empty_latent.",
        "ja": "Ayaori Size Selector: latent_type が latent_from_image ですが、画像が接続されていません。"
              "画像をつなぐか、latent_type を empty_latent に切り替えてください。",
        "zh-CN": "Ayaori Size Selector: latent_type 为 latent_from_image，但未连接图像。"
                 "请连接图像，或将 latent_type 切换为 empty_latent。",
        "zh-TW": "Ayaori Size Selector: latent_type 為 latent_from_image，但未連接圖像。"
                 "請連接圖像，或將 latent_type 切換為 empty_latent。",
    },
    # Scale Calcの幅・高さが決まらない（入力が未接続で、pipeが無いか、pipeに大きさが無い）。1024で黙って
    # 計算しない（Size Selectorを使わない人は幅・高さを自分でつなぐので、空は設定の誤り）。片方の軸だけでも同じ文
    "scale_calc_size_missing": {
        "code": "scale_calc_size_missing",
        "node": "Ayaori Scale Calc",
        "en": "Ayaori Scale Calc: the width or height cannot be determined. Connect the unconnected width or height, "
              "or connect an ayaori_pipe that has passed through Ayaori Size Selector.",
        "ja": "Ayaori Scale Calc: 幅または高さが決まりません。未接続のwidth・heightをつなぐか、"
              "Ayaori Size Selectorを通したayaori_pipeをつないでください。",
        "zh-CN": "Ayaori Scale Calc: 宽度或高度无法确定。请连接未连接的 width 或 height，"
                 "或连接经过 Ayaori Size Selector 的 ayaori_pipe。",
        "zh-TW": "Ayaori Scale Calc: 寬度或高度無法確定。請連接未連接的 width 或 height，"
                 "或連接經過 Ayaori Size Selector 的 ayaori_pipe。",
    },
    "scale_calc_size_not_set": {
        "code": "scale_calc_size_not_set",
        "node": "Ayaori Scale Calc",
        "en": "Ayaori Scale Calc: the received ayaori_pipe has no size (it has not passed through Ayaori Size Selector). "
              "Connect it from after Size Selector, or connect the unconnected width or height.",
        "ja": "Ayaori Scale Calc: 受け取ったayaori_pipeに大きさがありません（Ayaori Size Selectorを通っていません）。"
              "Size Selectorの後ろからつなぐか、未接続のwidth・heightをつないでください。",
        "zh-CN": "Ayaori Scale Calc: 收到的 ayaori_pipe 没有尺寸（未经过 Ayaori Size Selector）。"
                 "请从 Size Selector 之后连接，或连接未连接的 width 或 height。",
        "zh-TW": "Ayaori Scale Calc: 收到的 ayaori_pipe 沒有尺寸（未經過 Ayaori Size Selector）。"
                 "請從 Size Selector 之後連接，或連接未連接的 width 或 height。",
    },
    # profileの解像度の番号の範囲外・解像度なし・使えない大きさ。
    # {index} は選んだ番号、{count} はprofileの解像度の行数、{line} は使えない行
    "size_selector_resolution_out_of_range": {
        "code": "resolution_out_of_range",
        "node": "Ayaori Size Selector",
        "en": "Ayaori Size Selector: resolution_select #{index} is not in the profile resolutions ({count} line(s)). "
              "Choose the resolution again; if the list is out of date, reload the profile in the Ayaori Profile Selector.",
        "ja": "Ayaori Size Selector: resolution_select の {index} 番は、profile の解像度（{count} 行）にありません。"
              "解像度を選び直してください。候補が古い時は、Ayaori Profile Selector で profile を読み込み直してください。",
        "zh-CN": "Ayaori Size Selector: resolution_select 的第 {index} 项不在 profile 的分辨率中（共 {count} 行）。"
                 "请重新选择分辨率；如果候选已过期，请在 Ayaori Profile Selector 中重新读取 profile。",
        "zh-TW": "Ayaori Size Selector: resolution_select 的第 {index} 項不在 profile 的解析度中（共 {count} 行）。"
                 "請重新選擇解析度；如果候選已過期，請在 Ayaori Profile Selector 中重新讀取 profile。",
    },
    "size_selector_no_profile_resolutions": {
        "code": "no_profile_resolutions",
        "node": "Ayaori Size Selector",
        "en": "Ayaori Size Selector: the profile has no resolutions (target_resolutions). "
              "Enter them in the Ayaori Profile Selector, or set use_profile_resolution to Local.",
        "ja": "Ayaori Size Selector: profile に解像度（target_resolutions）が入っていません。"
              "Ayaori Profile Selector で解像度を入力するか、use_profile_resolution を Local にしてください。",
        "zh-CN": "Ayaori Size Selector: profile 中没有分辨率（target_resolutions）。"
                 "请在 Ayaori Profile Selector 中输入分辨率，或将 use_profile_resolution 设为 Local。",
        "zh-TW": "Ayaori Size Selector: profile 中沒有解析度（target_resolutions）。"
                 "請在 Ayaori Profile Selector 中輸入解析度，或將 use_profile_resolution 設為 Local。",
    },
    "size_selector_resolution_unreadable": {
        "code": "resolution_unreadable",
        "node": "Ayaori Size Selector",
        "en": "Ayaori Size Selector: line #{index} \"{line}\" of the profile resolutions is not a usable size. "
              "Start the line with the width and height joined by the letter x, using ASCII digits "
              "(each from 16 to 16384, e.g. 1216x832). Fix target_resolutions in the Ayaori Profile Selector.",
        "ja": "Ayaori Size Selector: profile の解像度の {index} 行目「{line}」は、使える大きさではありません。"
              "行の先頭に「幅x高さ」を半角の数字と x で書いてください（幅・高さは 16〜16384。例: 1216x832）。"
              "Ayaori Profile Selector の target_resolutions を直してください。",
        "zh-CN": "Ayaori Size Selector: profile 分辨率的第 {index} 行“{line}”不是可用的尺寸。"
                 "请在行首用半角数字和 x 写成「宽x高」（宽和高为 16～16384，例如 1216x832）。"
                 "请在 Ayaori Profile Selector 中修正 target_resolutions。",
        "zh-TW": "Ayaori Size Selector: profile 解析度的第 {index} 行「{line}」不是可用的尺寸。"
                 "請在行首用半形數字和 x 寫成「寬x高」（寬和高為 16～16384，例如 1216x832）。"
                 "請在 Ayaori Profile Selector 中修正 target_resolutions。",
    },
}

# 未確定の印のある欄でSelectorを実行した時。{fields} は欄の名前を区画の並びで、
# 英語は「, 」、他は「、」でつないだもの
MESSAGES["selector_sampling_undetermined"] = {
    "code": "sampling_undetermined",
    "node": "Ayaori Profile Selector",
    "en": "Ayaori Profile Selector: some model sampling settings could not be determined: {fields}\n"
          "Check and reselect their values in the window, or save the profile.",
    "ja": "Ayaori Profile Selector: サンプリングの方式を判定できなかった設定項目があります: {fields}\n"
          "ウインドウでその設定項目の値を確かめて選び直すか、profileを保存してください。",
    "zh-CN": "Ayaori Profile Selector: 以下模型采样设置无法判定：{fields}\n"
             "请在窗口中确认并重新选择这些设置项的值，或保存profile。",
    "zh-TW": "Ayaori Profile Selector: 以下模型取樣設定無法判定：{fields}\n"
             "請在視窗中確認並重新選擇這些設定項目的值，或儲存profile。",
}
# The Selector's hidden `sampling_detected` (the load's detection) cannot be read
MESSAGES["selector_sampling_detected_invalid"] = {
    "code": "sampling_detected_invalid",
    "node": "Ayaori Profile Selector",
    "en": "Ayaori Profile Selector: the model sampling detected at load cannot be read. Load the model again in the "
          "window.",
    "ja": "Ayaori Profile Selector: 読込時のサンプリングの方式の判定結果を読めません。ウインドウでmodelを読み込み直して"
          "ください。",
    "zh-CN": "Ayaori Profile Selector: 无法读取加载时判定的模型采样设置。请在窗口中重新加载模型。",
    "zh-TW": "Ayaori Profile Selector: 無法讀取載入時判定的模型取樣設定。請在視窗中重新載入模型。",
}

# Ayaori Prompt Server: the text output of Ayaori List Extractor is wired
# straight into prompt_input. That output has the <lora:...> blocks removed,
# so the List's LoRAs would be left out without a word. {node} is the id of
# the List Extractor.
MESSAGES["server_list_text_into_prompt_input"] = {
    "code": "server_list_text_into_prompt_input",
    "node": "Ayaori Prompt Server",
    "en": "Ayaori Prompt Server: list_text of Ayaori List Extractor (#{node}) is connected to prompt_input. Its LoRAs "
          "would be left out. Connect ayaori_list_text of the List Extractor to ayaori_list_text of this node instead.",
    "ja": "Ayaori Prompt Server: Ayaori List Extractor（#{node}）の list_text が prompt_input につながっています。"
          "このままではListのLoRAが使われません。List Extractor の ayaori_list_text を、このノードの ayaori_list_text "
          "につないでください。",
    "zh-CN": "Ayaori Prompt Server: Ayaori List Extractor（#{node}）的 list_text 连接到了 prompt_input。这样 List 中的 "
             "LoRA 不会被使用。请改为将 List Extractor 的 ayaori_list_text 连接到本节点的 ayaori_list_text。",
    "zh-TW": "Ayaori Prompt Server: Ayaori List Extractor（#{node}）的 list_text 連接到了 prompt_input。這樣 List 中的 "
             "LoRA 不會被使用。請改為將 List Extractor 的 ayaori_list_text 連接到本節點的 ayaori_list_text。",
}

# Ayaori Prompt Server: both ayaori_list_text and prompt_input are connected.
# Which one to use is not left to a guess.
MESSAGES["server_list_and_prompt_input"] = {
    "code": "server_list_and_prompt_input",
    "node": "Ayaori Prompt Server",
    "en": "Ayaori Prompt Server: Both ayaori_list_text and prompt_input are connected. Connect only one of them.",
    "ja": "Ayaori Prompt Server: ayaori_list_text と prompt_input の両方がつながっています。どちらか1つだけをつないで"
          "ください。",
    "zh-CN": "Ayaori Prompt Server: ayaori_list_text 和 prompt_input 都已连接。请只连接其中一个。",
    "zh-TW": "Ayaori Prompt Server: ayaori_list_text 和 prompt_input 都已連接。請只連接其中一個。",
}

# Ayaori LoRA Loader, remapping block numbers. {file} is the user's table file.
MESSAGES["lora_remap_table_unreadable"] = {
    "code": "lora_remap_table_unreadable",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The remap table {file} cannot be read. Fix the file, or move it away.",
    "ja": "Ayaori LoRA Loader: 張り替えの表 {file} を読めません。ファイルを直すか、別の場所へ移してください。",
    "zh-CN": "Ayaori LoRA Loader: 无法读取重映射表 {file}。请修正该文件，或将其移到别处。",
    "zh-TW": "Ayaori LoRA Loader: 無法讀取重映射表 {file}。請修正該檔案，或將其移到別處。",
}

MESSAGES["lora_remap_table_invalid"] = {
    "code": "lora_remap_table_invalid",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The remap table {file} cannot be used. Fix the file, or move it away.",
    "ja": "Ayaori LoRA Loader: 張り替えの表 {file} の形が正しくありません。ファイルを直すか、別の場所へ移してください。",
    "zh-CN": "Ayaori LoRA Loader: 重映射表 {file} 的格式不正确。请修正该文件，或将其移到别处。",
    "zh-TW": "Ayaori LoRA Loader: 重映射表 {file} 的格式不正確。請修正該檔案，或將其移到別處。",
}

# The model's structure has a table, but its block list cannot be read.
MESSAGES["lora_remap_model_unreadable"] = {
    "code": "lora_remap_model_unreadable",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The blocks of the {structure} model cannot be counted, so LoRAs cannot be remapped. "
          "Set remap to off to apply LoRAs as they are.",
    "ja": "Ayaori LoRA Loader: {structure} のmodelの層を数えられないため、LoRAを張り替えられません。張り替えずに当てる時は "
          "remap を off にしてください。",
    "zh-CN": "Ayaori LoRA Loader: 无法统计 {structure} 模型的层数，因此无法重映射 LoRA。若要不重映射直接应用，请将 remap 设为 off。",
    "zh-TW": "Ayaori LoRA Loader: 無法統計 {structure} 模型的層數，因此無法重映射 LoRA。若要不重映射直接套用，請將 remap 設為 off。",
}

# A LoRA made for more blocks than the model has: its blocks do not exist there.
MESSAGES["lora_remap_reverse"] = {
    "code": "lora_remap_reverse",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The LoRA \"{name}\" was made for a model with {source} blocks, but the model has "
          "{target}. It cannot be remapped to fewer blocks. Use a LoRA made for this model.",
    "ja": "Ayaori LoRA Loader: LoRA「{name}」は {source} 層のmodel用ですが、このmodelは {target} 層です。層の少ないmodelへは"
          "張り替えられません。このmodel用のLoRAを使ってください。",
    "zh-CN": "Ayaori LoRA Loader: LoRA“{name}”是为 {source} 层的模型制作的，但当前模型只有 {target} 层。无法重映射到层数更少的"
             "模型。请使用为该模型制作的 LoRA。",
    "zh-TW": "Ayaori LoRA Loader: LoRA「{name}」是為 {source} 層的模型製作的，但目前模型只有 {target} 層。無法重映射到層數更少的"
             "模型。請使用為該模型製作的 LoRA。",
}

# No table leads from the LoRA's block count to the model's.
MESSAGES["lora_remap_no_table"] = {
    "code": "lora_remap_no_table",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The LoRA \"{name}\" was made for a model with {source} blocks, and there is no remap "
          "table from {source} to {target} blocks. Add a table, or set remap to off.",
    "ja": "Ayaori LoRA Loader: LoRA「{name}」は {source} 層のmodel用で、{source} 層から {target} 層への張り替えの表がありません。"
          "表を足すか、remap を off にしてください。",
    "zh-CN": "Ayaori LoRA Loader: LoRA“{name}”是为 {source} 层的模型制作的，没有从 {source} 层到 {target} 层的重映射表。请添加"
             "重映射表，或将 remap 设为 off。",
    "zh-TW": "Ayaori LoRA Loader: LoRA「{name}」是為 {source} 層的模型製作的，沒有從 {source} 層到 {target} 層的重映射表。請新增"
             "重映射表，或將 remap 設為 off。",
}

# The model wired into the Loader is not the profile's model (another
# structure or variant), so the table chosen by the profile would be wrong.
MESSAGES["lora_remap_model_mismatch"] = {
    "code": "lora_remap_model_mismatch",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The connected model ({structure}, variant {actual}) is not the profile's model "
          "(variant {profile}). Connect the model of the profile, or set remap to off.",
    "ja": "Ayaori LoRA Loader: つながっているmodel（{structure}、variant {actual}）が、profileのmodel（variant {profile}）と"
          "違います。profileのmodelをつなぐか、remap を off にしてください。",
    "zh-CN": "Ayaori LoRA Loader: 连接的模型（{structure}，variant {actual}）与 profile 的模型（variant {profile}）不同。请连接 "
             "profile 的模型，或将 remap 设为 off。",
    "zh-TW": "Ayaori LoRA Loader: 連接的模型（{structure}，variant {actual}）與 profile 的模型（variant {profile}）不同。請連接 "
             "profile 的模型，或將 remap 設為 off。",
}

# A remap is needed, but the model's variant is not registered.
MESSAGES["lora_remap_variant_unknown"] = {
    "code": "lora_remap_variant_unknown",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: A LoRA needs remapping, but the variant of this {structure} model is not registered. "
          "Register the variant in the Ayaori Profile Selector window, or set remap to off.",
    "ja": "Ayaori LoRA Loader: LoRAの張り替えが必要ですが、この {structure} のmodelのvariantが登録されていません。"
          "Ayaori Profile Selector のウインドウでvariantを登録するか、remap を off にしてください。",
    "zh-CN": "Ayaori LoRA Loader: LoRA 需要重映射，但该 {structure} 模型的 variant 尚未登记。请在 Ayaori Profile Selector "
             "窗口中登记 variant，或将 remap 设为 off。",
    "zh-TW": "Ayaori LoRA Loader: LoRA 需要重映射，但該 {structure} 模型的 variant 尚未登記。請在 Ayaori Profile Selector "
             "視窗中登記 variant，或將 remap 設為 off。",
}

# Ayaori LoRA Loader の文。{source} is the input the row came from, {row} its
# number in that input (counted from 1).
MESSAGES["lora_loader_bad_row"] = {
    "code": "lora_loader_bad_row",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: LoRA {row} in {source} is not a name and two strengths. Check the node connected "
          "to {source}.",
    "ja": "Ayaori LoRA Loader: {source} の{row}番目のLoRAが、名前と2つの強さの形になっていません。{source} につないだ"
          "ノードを確かめてください。",
    "zh-CN": "Ayaori LoRA Loader: {source} 中的第 {row} 个 LoRA 不是“名称和两个强度”的形式。请检查连接到 {source} 的节点。",
    "zh-TW": "Ayaori LoRA Loader: {source} 中的第 {row} 個 LoRA 不是「名稱和兩個強度」的形式。請檢查連接到 {source} 的節點。",
}

MESSAGES["lora_loader_not_found"] = {
    "code": "lora_loader_not_found",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The LoRA \"{name}\" was not found in the ComfyUI LoRA folders.",
    "ja": "Ayaori LoRA Loader: LoRA「{name}」がComfyUIのLoRAフォルダに見つかりません。",
    "zh-CN": "Ayaori LoRA Loader: 在 ComfyUI 的 LoRA 文件夹中找不到 LoRA“{name}”。",
    "zh-TW": "Ayaori LoRA Loader: 在 ComfyUI 的 LoRA 資料夾中找不到 LoRA「{name}」。",
}

# An absolute path outside every LoRA folder. The stack comes from the
# workflow, so a file elsewhere is not read.
MESSAGES["lora_loader_outside_folder"] = {
    "code": "lora_loader_outside_folder",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The LoRA \"{name}\" is outside the ComfyUI LoRA folders. Move the file into a LoRA "
          "folder.",
    "ja": "Ayaori LoRA Loader: LoRA「{name}」がComfyUIのLoRAフォルダの外にあります。ファイルをLoRAフォルダへ移してください。",
    "zh-CN": "Ayaori LoRA Loader: LoRA“{name}”位于 ComfyUI 的 LoRA 文件夹之外。请将文件移到 LoRA 文件夹中。",
    "zh-TW": "Ayaori LoRA Loader: LoRA「{name}」位於 ComfyUI 的 LoRA 資料夾之外。請將檔案移到 LoRA 資料夾中。",
}

# A LoRA file that cannot be read (broken or not fully downloaded). Only the
# file name is shown: the reading error itself carries the full path.
MESSAGES["lora_loader_unreadable"] = {
    "code": "lora_loader_unreadable",
    "node": "Ayaori LoRA Loader",
    "en": "Ayaori LoRA Loader: The LoRA \"{name}\" could not be read. The file may be broken or not fully "
          "downloaded. Download it again.",
    "ja": "Ayaori LoRA Loader: LoRA「{name}」を読み込めません。ファイルが壊れているか、ダウンロードが途中で止まっている"
          "可能性があります。ダウンロードし直してください。",
    "zh-CN": "Ayaori LoRA Loader: 无法读取 LoRA“{name}”。文件可能已损坏或未下载完整。请重新下载。",
    "zh-TW": "Ayaori LoRA Loader: 無法讀取 LoRA「{name}」。檔案可能已損壞或未下載完整。請重新下載。",
}

# Ayaori Universal Loader の文。
# codeは鍵と同じ。{node} は止めたノードの表示名
_LOADER = "Ayaori Universal Loader"
MESSAGES.update({
    "loader_config_missing": {
        "code": "loader_config_missing",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: ayaori_profile_config is not connected. "
              "Connect the ayaori_profile_config output of Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: ayaori_profile_config がつながっていません。"
              "Ayaori Profile Selector の ayaori_profile_config の出力をつないでください。",
        "zh-CN": "Ayaori Universal Loader: 未连接 ayaori_profile_config。请连接 Ayaori Profile Selector 的 "
                 "ayaori_profile_config 输出。",
        "zh-TW": "Ayaori Universal Loader: 未連接 ayaori_profile_config。請連接 Ayaori Profile Selector 的 "
                 "ayaori_profile_config 輸出。",
    },
    # {detail} は形の違う項目のpathと、その理由
    "loader_config_invalid": {
        "code": "loader_config_invalid",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the Ayaori Profile Config is malformed at {detail}. "
              "Connect it directly from Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: Ayaori Profile Config の {detail} の形が違います。"
              "Ayaori Profile Selector から直接つないでください。",
        "zh-CN": "Ayaori Universal Loader: Ayaori Profile Config 的 {detail} 格式不正确。"
                 "请直接从 Ayaori Profile Selector 连接。",
        "zh-TW": "Ayaori Universal Loader: Ayaori Profile Config 的 {detail} 格式不正確。"
                 "請直接從 Ayaori Profile Selector 連接。",
    },
    # {details} はProfile Selectorと同じ規則で見つかった問題（codeと欄の名前と直し方）を「 | 」でつないだもの
    "loader_load_settings_invalid": {
        "code": "loader_load_settings_invalid",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the load settings cannot work: {details}. Fix these in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: この読込の設定では読めません: {details}。Ayaori Profile Selector で直してください。",
        "zh-CN": "Ayaori Universal Loader: 此加载设置无法加载：{details}。请在 Ayaori Profile Selector 中修正。",
        "zh-TW": "Ayaori Universal Loader: 此載入設定無法載入：{details}。請在 Ayaori Profile Selector 中修正。",
    },
    "loader_model_not_found": {
        "code": "loader_model_not_found",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the model file {name} was not found in the model folders ComfyUI knows. "
              "Choose the model again in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: modelのfile {name} が、ComfyUIのモデルのフォルダに見つかりません。"
              "Ayaori Profile Selector でmodelを選び直してください。",
        "zh-CN": "Ayaori Universal Loader: 在 ComfyUI 的模型文件夹中找不到模型文件 {name}。"
                 "请在 Ayaori Profile Selector 中重新选择模型。",
        "zh-TW": "Ayaori Universal Loader: 在 ComfyUI 的模型資料夾中找不到模型檔案 {name}。"
                 "請在 Ayaori Profile Selector 中重新選擇模型。",
    },
    # {field} はSelectorの欄の名前（text_encoder_1〜4、vae_name）
    "loader_part_not_found": {
        "code": "loader_part_not_found",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the file {name} in {field} was not found. Choose it again in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: {field} のfile {name} が見つかりません。Ayaori Profile Selector で選び直してください。",
        "zh-CN": "Ayaori Universal Loader: 找不到 {field} 的文件 {name}。请在 Ayaori Profile Selector 中重新选择。",
        "zh-TW": "Ayaori Universal Loader: 找不到 {field} 的檔案 {name}。請在 Ayaori Profile Selector 中重新選擇。",
    },
    "loader_type_unsupported": {
        "code": "loader_type_unsupported",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: load_type {load_type} is not supported. "
              "Use the loader node of that type instead of Ayaori Universal Loader.",
        "ja": "Ayaori Universal Loader: load_type {load_type} には対応していません。"
              "Ayaori Universal Loader の代わりに、その種類のローダーノードを使ってください。",
        "zh-CN": "Ayaori Universal Loader: 不支持 load_type {load_type}。请改用该类型的加载器节点。",
        "zh-TW": "Ayaori Universal Loader: 不支援 load_type {load_type}。請改用該類型的載入器節點。",
    },
    # {part} は text encoder か VAE
    "loader_part_missing": {
        "code": "loader_part_missing",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the checkpoint {name} has no {part}, and none is chosen. "
              "Choose the {part} in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: checkpoint {name} には {part} が入っておらず、選ばれてもいません。"
              "Ayaori Profile Selector で {part} を選んでください。",
        "zh-CN": "Ayaori Universal Loader: checkpoint {name} 不包含 {part}，也没有选择。"
                 "请在 Ayaori Profile Selector 中选择 {part}。",
        "zh-TW": "Ayaori Universal Loader: checkpoint {name} 不包含 {part}，也沒有選擇。"
                 "請在 Ayaori Profile Selector 中選擇 {part}。",
    },
    # Universal Loaderのmodel sampling。Profileの値はSelectorで直し、Localの値（とflux_width・flux_height）は
    # Loaderの欄で直すので、文を2つに分けて同じcodeにする
    "loader_sampling_invalid": {
        "code": "loader_sampling_invalid",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the profile's model sampling value cannot be applied: {field} = {value} "
              "(allowed: {allowed}). Fix it in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: profileのmodel samplingの値を掛けられません: {field} = {value}"
              "（使える値: {allowed}）。Ayaori Profile Selector で直してください。",
        "zh-CN": "Ayaori Universal Loader: 无法应用 profile 的 model sampling 值：{field} = {value}"
                 "（可用值：{allowed}）。请在 Ayaori Profile Selector 中修正。",
        "zh-TW": "Ayaori Universal Loader: 無法套用 profile 的 model sampling 值：{field} = {value}"
                 "（可用值：{allowed}）。請在 Ayaori Profile Selector 中修正。",
    },
    "loader_sampling_invalid_local": {
        "code": "loader_sampling_invalid",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the field {field} cannot be applied: {value} (allowed: {allowed}). "
              "Fix the field on Ayaori Universal Loader.",
        "ja": "Ayaori Universal Loader: 欄 {field} の値を掛けられません: {value}（使える値: {allowed}）。"
              "Ayaori Universal Loader の欄で直してください。",
        "zh-CN": "Ayaori Universal Loader: 无法应用字段 {field} 的值：{value}（可用值：{allowed}）。"
                 "请在 Ayaori Universal Loader 的字段中修正。",
        "zh-TW": "Ayaori Universal Loader: 無法套用欄位 {field} 的值：{value}（可用值：{allowed}）。"
                 "請在 Ayaori Universal Loader 的欄位中修正。",
    },
    "loader_sampling_failed": {
        "code": "loader_sampling_failed",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: applying the model sampling to {name} ({kind}) failed: {error}",
        "ja": "Ayaori Universal Loader: {name}（{kind}）にmodel samplingを掛けられませんでした: {error}",
        "zh-CN": "Ayaori Universal Loader: 无法对 {name}（{kind}）应用 model sampling：{error}",
        "zh-TW": "Ayaori Universal Loader: 無法對 {name}（{kind}）套用 model sampling：{error}",
    },
    "loader_sampling_kind_mismatch": {
        "code": "loader_sampling_kind_mismatch",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: Ayaori Profile Selector detected the sampling kind {detected}, but the loaded "
              "model {name} is {kind}. Reload the model in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: Ayaori Profile Selector が判定したサンプリングの種類は {detected} ですが、"
              "読み込んだ {name} は {kind} です。Ayaori Profile Selector でモデルを読み直してください。",
        "zh-CN": "Ayaori Universal Loader: Ayaori Profile Selector 判定的采样类型为 {detected}，但加载的 {name} 为 "
                 "{kind}。请在 Ayaori Profile Selector 中重新加载模型。",
        "zh-TW": "Ayaori Universal Loader: Ayaori Profile Selector 判定的取樣類型為 {detected}，但載入的 {name} 為 "
                 "{kind}。請在 Ayaori Profile Selector 中重新載入模型。",
    },
    # 警告（止めない）。info・コンソール・通知に同じ文を出す
    "loader_architecture_mismatch": {
        "code": "loader_architecture_mismatch",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the model is {model}, but Ayaori Profile Selector detected {detected}. "
              "Reload the model in Ayaori Profile Selector if this is not intended.",
        "ja": "Ayaori Universal Loader: モデルは {model} ですが、Ayaori Profile Selector の判定は {detected} です。"
              "意図したものでなければ、Ayaori Profile Selector でモデルを読み直してください。",
        "zh-CN": "Ayaori Universal Loader: 模型为 {model}，但 Ayaori Profile Selector 判定为 {detected}。"
                 "如非预期，请在 Ayaori Profile Selector 中重新加载模型。",
        "zh-TW": "Ayaori Universal Loader: 模型為 {model}，但 Ayaori Profile Selector 判定為 {detected}。"
                 "如非預期，請在 Ayaori Profile Selector 中重新載入模型。",
    },
    "loader_extension_mismatch": {
        "code": "loader_extension_mismatch",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: load_type {load_type} does not match the file {name}. "
              "Use gguf_unet for a .gguf file and another load_type for other files, in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: load_type {load_type} とfile {name} が合いません。"
              "Ayaori Profile Selector で、.gguf のfileには gguf_unet、それ以外のfileには他の load_type を選んでください。",
        "zh-CN": "Ayaori Universal Loader: load_type {load_type} 与文件 {name} 不匹配。"
                 "请在 Ayaori Profile Selector 中为 .gguf 文件选择 gguf_unet，其他文件选择其他 load_type。",
        "zh-TW": "Ayaori Universal Loader: load_type {load_type} 與檔案 {name} 不相符。"
                 "請在 Ayaori Profile Selector 中為 .gguf 檔案選擇 gguf_unet，其他檔案選擇其他 load_type。",
    },
    "gguf_backend_missing": {
        "code": "gguf_backend_missing",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: reading {name} needs a gguf custom node, but none is installed. "
              "Install ComfyUI-GGUF (city96, or a fork such as Rebel) or gguf (calcuis).",
        "ja": "Ayaori Universal Loader: {name} を読むにはggufのカスタムノードが要りますが、入っていません。"
              "ComfyUI-GGUF（city96、またはRebel等の派生）か gguf（calcuis）を入れてください。",
        "zh-CN": "Ayaori Universal Loader: 读取 {name} 需要 gguf 自定义节点，但未安装。"
                 "请安装 ComfyUI-GGUF（city96，或 Rebel 等分支）或 gguf（calcuis）。",
        "zh-TW": "Ayaori Universal Loader: 讀取 {name} 需要 gguf 自訂節點，但未安裝。"
                 "請安裝 ComfyUI-GGUF（city96，或 Rebel 等分支）或 gguf（calcuis）。",
    },
    "gguf_file_unreadable": {
        "code": "gguf_file_unreadable",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: the gguf file {name} cannot be read ({reason}). "
              "The file is damaged or is not a gguf file. Download it again or choose another file.",
        "ja": "Ayaori Universal Loader: ggufのfile {name} を読めません（{reason}）。"
              "fileが壊れているか、ggufのfileではありません。ダウンロードし直すか、別のfileを選んでください。",
        "zh-CN": "Ayaori Universal Loader: 无法读取 gguf 文件 {name}（{reason}）。"
                 "文件已损坏或不是 gguf 文件。请重新下载或选择其他文件。",
        "zh-TW": "Ayaori Universal Loader: 無法讀取 gguf 檔案 {name}（{reason}）。"
                 "檔案已損壞或不是 gguf 檔案。請重新下載或選擇其他檔案。",
    },
    # {packs} は、その種類を読めるカスタムノードの名前
    "gguf_arch_unsupported": {
        "code": "gguf_arch_unsupported",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: no installed gguf custom node can read the model type {arch} of {name}. "
              "Install one that can: {packs}.",
        "ja": "Ayaori Universal Loader: {name} のmodelの種類 {arch} を読めるggufのカスタムノードが入っていません。"
              "読めるものを入れてください: {packs}。",
        "zh-CN": "Ayaori Universal Loader: 已安装的 gguf 自定义节点都无法读取 {name} 的模型类型 {arch}。"
                 "请安装可读取的节点：{packs}。",
        "zh-TW": "Ayaori Universal Loader: 已安裝的 gguf 自訂節點都無法讀取 {name} 的模型類型 {arch}。"
                 "請安裝可讀取的節點：{packs}。",
    },
    "gguf_load_failed": {
        "code": "gguf_load_failed",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: {backend} could not load {name}: {error}",
        "ja": "Ayaori Universal Loader: {backend} で {name} を読めませんでした: {error}",
        "zh-CN": "Ayaori Universal Loader: {backend} 无法加载 {name}：{error}",
        "zh-TW": "Ayaori Universal Loader: {backend} 無法載入 {name}：{error}",
    },
    # {details} は読めない理由（file名と種類）
    "gguf_text_encoder_unsupported": {
        "code": "gguf_text_encoder_unsupported",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: no installed gguf custom node can read this set of text encoders: {details}. "
              "Choose other files in Ayaori Profile Selector, or install a gguf custom node that can read them.",
        "ja": "Ayaori Universal Loader: このtext encoderの組を読めるggufのカスタムノードが入っていません: {details}。"
              "Ayaori Profile Selector で別のfileを選ぶか、読めるggufのカスタムノードを入れてください。",
        "zh-CN": "Ayaori Universal Loader: 已安装的 gguf 自定义节点都无法读取这组 text encoder：{details}。"
                 "请在 Ayaori Profile Selector 中选择其他文件，或安装可读取的 gguf 自定义节点。",
        "zh-TW": "Ayaori Universal Loader: 已安裝的 gguf 自訂節點都無法讀取這組 text encoder：{details}。"
                 "請在 Ayaori Profile Selector 中選擇其他檔案，或安裝可讀取的 gguf 自訂節點。",
    },
    "gguf_vae_backend_missing": {
        "code": "gguf_vae_backend_missing",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: reading the gguf VAE {name} needs gguf (calcuis). Install it, or choose a "
              "VAE that is not gguf.",
        "ja": "Ayaori Universal Loader: ggufのVAE {name} を読むには gguf（calcuis）が要ります。"
              "入れるか、gguf以外のVAEを選んでください。",
        "zh-CN": "Ayaori Universal Loader: 读取 gguf VAE {name} 需要 gguf（calcuis）。请安装，或选择非 gguf 的 VAE。",
        "zh-TW": "Ayaori Universal Loader: 讀取 gguf VAE {name} 需要 gguf（calcuis）。請安裝，或選擇非 gguf 的 VAE。",
    },
    # {kind} は general.type の値（clip-vision、mmproj）
    "gguf_vision_part_unsupported": {
        "code": "gguf_vision_part_unsupported",
        "node": _LOADER,
        "en": "Ayaori Universal Loader: {name} is a vision part ({kind}), not a text encoder. "
              "Choose a text encoder file in Ayaori Profile Selector.",
        "ja": "Ayaori Universal Loader: {name} は画像を読む部品（{kind}）で、text encoderではありません。"
              "Ayaori Profile Selector でtext encoderのfileを選んでください。",
        "zh-CN": "Ayaori Universal Loader: {name} 是视觉部件（{kind}），不是 text encoder。"
                 "请在 Ayaori Profile Selector 中选择 text encoder 文件。",
        "zh-TW": "Ayaori Universal Loader: {name} 是視覺元件（{kind}），不是 text encoder。"
                 "請在 Ayaori Profile Selector 中選擇 text encoder 檔案。",
    },
})

# 待ち時間の書き方（120秒未満は秒、2時間未満は分、それ以上は時間。分と時間は四捨五入）
# 英語だけのエラー文。MESSAGES（4言語の辞書）とは分けて持ち、english_text()で引く。
# 形はtext()の英語と同じ（文の末尾に空白とcode）
ENGLISH_MESSAGES = {
    # {ids} は番号を数値の順に「, 」でつないだもの
    "size_selector_multiple_profile_selectors": {
        "code": "size_selector_multiple_profile_selectors",
        "node": "Ayaori Size Selector",
        "en": "Ayaori Size Selector: More than one Ayaori Profile Selector is connected to this ayaori_pipe (#{ids}). "
              "Do not switch between them; use a separate Ayaori Profile Selector, Ayaori Control Center and "
              "Ayaori Size Selector for each model.",
    },
    # Ayaori Image Saverの保存先がoutputの外を指す時。pathは入れない
    "saver_filename_escapes_output_root": {
        "code": "filename_escapes_output_root",
        "node": "Ayaori Image Saver",
        "en": "Ayaori Image Saver: filename_format points outside the output folder. "
              "Remove \"..\" and absolute paths from filename_format.",
    },
}

# 文はノードの名前で始める決まりのため、ノードごとに項目を持つ。
# {model} は「（model: …）」の部分（無ければ空）。{families} は登録の今の名前を言語の区切りでつないだもの
# （unsupported_model_family() が組む）
_UNSUPPORTED_MODEL_FAMILY = {
    "en": '{node}: model_family "{family}" is not registered{model}.\n'
          'Register it with "Register family" in the Ayaori Profile Selector window, '
          "or choose a registered family.\nRegistered: {families}",
    "ja": "{node}: model_family「{family}」は登録されていません{model}。\n"
          "Ayaori Profile Selectorのウインドウの「familyを登録」で登録するか、登録済みのfamilyを選んでください。\n"
          "登録済み: {families}",
    "zh-CN": "{node}: model_family「{family}」未注册{model}。\n"
             "请在 Ayaori Profile Selector 的窗口中用「注册family」注册，或选择已注册的family。\n"
             "已注册: {families}",
    "zh-TW": "{node}: model_family「{family}」尚未註冊{model}。\n"
             "請在 Ayaori Profile Selector 的視窗中以「註冊family」註冊，或選擇已註冊的family。\n"
             "已註冊: {families}",
}
_UNSUPPORTED_MODEL_FAMILY_KEYS = {"Ayaori Prompt Server": "server_unsupported_model_family"}
for _node, _key in _UNSUPPORTED_MODEL_FAMILY_KEYS.items():
    MESSAGES[_key] = {"code": "unsupported_model_family", "node": _node,
                      **{lang: s.replace("{node}", _node) for lang, s in _UNSUPPORTED_MODEL_FAMILY.items()}}
del _node, _key

# Selectorのstatusの文（エラーではないので末尾にcodeを付けない。読込の応答の notices の message）
NOTICES = {
    "family_unregistered": {
        "en": 'model_family "{family}" is not registered (Ayaori Prompt Server will stop)',
        "ja": "model_family「{family}」は登録されていません（Serverで止まります）",
        "zh-CN": "model_family「{family}」未注册（Server 会停止）",
        "zh-TW": "model_family「{family}」尚未註冊（Server 會停止）",
    },
    "family_auto_registered": {
        "en": 'Registered the family "{family}" from the LoRA Manager value',
        "ja": "LoRA Managerの値でfamily「{family}」を登録しました",
        "zh-CN": "已用 LoRA Manager 的值注册family「{family}」",
        "zh-TW": "已用 LoRA Manager 的值註冊family「{family}」",
    },
    "variant_new_derivative": {
        "en": "A derivative not seen before was found for this structure ({cls}). You can register it as a variant",
        "ja": "この構造（{cls}）で、これまでと違う派生が見つかりました。variantとして登録できます",
        "zh-CN": "在此结构（{cls}）中发现了与之前不同的派生。可以注册为variant",
        "zh-TW": "在此結構（{cls}）中發現了與之前不同的衍生。可以註冊為variant",
    },
    "structure_undetectable": {
        "en": "The structure could not be detected ({reason})",
        "ja": "構造を判定できませんでした（{reason}）",
        "zh-CN": "无法判定结构（{reason}）",
        "zh-TW": "無法判定結構（{reason}）",
    },
    # profileもpresetも無いmodelのload_typeをfileの中身から決めた時
    "load_type_diffusion_model": {
        "en": "load_type was set to diffusion_model (the file contains no VAE or text encoder). "
              "Choose the text encoder and VAE.",
        "ja": "load_typeをdiffusion_modelにしました（fileにVAEかtext encoderが含まれていません）。"
              "text encoderとVAEを選んでください",
        "zh-CN": "已将load_type设为diffusion_model（file中不含VAE或text encoder）。请选择text encoder和VAE",
        "zh-TW": "已將load_type設為diffusion_model（file中不含VAE或text encoder）。請選擇text encoder和VAE",
    },
    # profileもpresetも無い .gguf
    "load_type_gguf": {
        "en": "load_type was set to gguf_unet because the file is a gguf file. Set the text encoder and VAE.",
        "ja": "ggufのfileのため、load_typeをgguf_unetに設定しました。text encoderとVAEを設定してください",
        "zh-CN": "该file是gguf格式，已将load_type设为gguf_unet。请设置text encoder和VAE",
        "zh-TW": "該file是gguf格式，已將load_type設為gguf_unet。請設定text encoder和VAE",
    },
    "load_type_undetectable": {
        "en": "Could not determine load_type ({reason}). Choose it.",
        "ja": "load_typeを判定できませんでした（{reason}）。選んでください",
        "zh-CN": "无法判定load_type（{reason}）。请选择",
        "zh-TW": "無法判定load_type（{reason}）。請選擇",
    },
}
# サンプリングの方式の一部を判定できなかった時のSelectorのstatus
NOTICES["sampling_undetermined"] = {
    "en": "Some model sampling settings could not be determined ({reason})",
    "ja": "サンプリングの方式の一部を判定できませんでした（{reason}）",
    "zh-CN": "无法判定部分模型采样设置（{reason}）",
    "zh-TW": "無法判定部分模型取樣設定（{reason}）",
}
# Ayaori Image Saverのstatusのmetadataの行。{format} は save_format、{reason} は失敗のcode
NOTICES.update({
    "saver_metadata_raw": {
        "en": "Metadata: raw (workflow and parameters included)",
        "ja": "メタデータ: raw（workflowとparametersを含む）",
        "zh-CN": "元数据: raw（包含 workflow 和 parameters）",
        "zh-TW": "中繼資料: raw（包含 workflow 和 parameters）",
    },
    "saver_metadata_raw_no_pipe": {
        "en": "Metadata: raw (workflow included; parameters not written because ayaori_pipe is not connected)",
        "ja": "メタデータ: raw（workflowを含む。ayaori_pipeが無いためparametersは書いていません）",
        "zh-CN": "元数据: raw（包含 workflow。未连接 ayaori_pipe，因此未写入 parameters）",
        "zh-TW": "中繼資料: raw（包含 workflow。未連接 ayaori_pipe，因此未寫入 parameters）",
    },
    "saver_metadata_stripped": {
        "en": "Metadata: none (metadata_mode is stripped)",
        "ja": "メタデータ: なし（metadata_modeがstripped）",
        "zh-CN": "元数据: 无（metadata_mode 为 stripped）",
        "zh-TW": "中繼資料: 無（metadata_mode 為 stripped）",
    },
    "saver_metadata_format": {
        "en": "Metadata: none ({format} files are saved without metadata)",
        "ja": "メタデータ: なし（{format}はメタデータを保存しません）",
        "zh-CN": "元数据: 无（{format} 不保存元数据）",
        "zh-TW": "中繼資料: 無（{format} 不儲存中繼資料）",
    },
    "saver_metadata_disabled": {
        "en": "Metadata: none (ComfyUI was started with --disable-metadata)",
        "ja": "メタデータ: なし（ComfyUIが--disable-metadataで起動されています）",
        "zh-CN": "元数据: 无（ComfyUI 以 --disable-metadata 启动）",
        "zh-TW": "中繼資料: 無（ComfyUI 以 --disable-metadata 啟動）",
    },
    "saver_metadata_failed": {
        "en": "Metadata: none (the metadata could not be built: {reason})",
        "ja": "メタデータ: なし（メタデータを組み立てられませんでした: {reason}）",
        "zh-CN": "元数据: 无（无法生成元数据: {reason}）",
        "zh-TW": "中繼資料: 無（無法產生中繼資料: {reason}）",
    },
})
# `{reason}`をcodeで受け、理由の文に置き換える項目
_REASON_NOTICES = ("structure_undetectable", "load_type_undetectable", "sampling_undetermined")
# 判定できない理由の文。header_too_large と missing は header_unreadable と同じ文
_REASONS = {
    # `not_safetensors`を改めた（ggufとzip形式のpickleも読む）
    "unsupported_format": {"en": "the file format is not supported", "ja": "対応していない形式です",
                           "zh-CN": "不支持的文件格式", "zh-TW": "不支援的檔案格式"},
    "header_unreadable": {"en": "the header could not be read", "ja": "headerを読めません",
                          "zh-CN": "无法读取header", "zh-TW": "無法讀取header"},
    "detection_none": {"en": "ComfyUI could not detect it", "ja": "ComfyUIが判定できません",
                       "zh-CN": "ComfyUI无法判定", "zh-TW": "ComfyUI無法判定"},
    "detection_failed": {"en": "an error occurred during detection", "ja": "判定中にエラーが起きました",
                         "zh-CN": "判定时发生错误", "zh-TW": "判定時發生錯誤"},
    "load_type_unsupported": {"en": "this load type is not detected (nunchaku)",
                              "ja": "この読込の種類は判定しません（nunchaku）",
                              "zh-CN": "不判定此加载类型（nunchaku）",
                              "zh-TW": "不判定此載入類型（nunchaku）"},
    # サンプリングの方式の判定
    "build_failed": {"en": "the model could not be built", "ja": "modelを組み立てられません",
                     "zh-CN": "无法构建model", "zh-TW": "無法建構model"},
    "gguf_value_needed": {"en": "the value needed for detection cannot be read from a gguf file",
                          "ja": "ggufのため、判定に必要な値を読めません",
                          "zh-CN": "由于是gguf，无法读取判定所需的值", "zh-TW": "由於是gguf，無法讀取判定所需的值"},
    "vpred_filename": {"en": "the file name indicates v-pred, but the file has no v-pred marker",
                       "ja": "file名はv-predを示していますが、fileにv-predの印がありません",
                       "zh-CN": "file名表示v-pred，但file中没有v-pred标记",
                       "zh-TW": "file名表示v-pred，但file中沒有v-pred標記"},
    "clip_layers_differ": {"en": "the default CLIP layers differ between the text encoder parts",
                           "ja": "CLIPの既定の層が部品ごとに違います",
                           "zh-CN": "各部分CLIP的默认层不同", "zh-TW": "各部分CLIP的預設層不同"},
}
_REASON_ALIASES = {"header_too_large": "header_unreadable", "missing": "header_unreadable"}

# Ayaori Prompt Server のsectionの誤りの文の部品。1行に1つ置く
_SECTION_PHRASES = {
    "outside": {
        "en": 'text outside any section is not used: "{quote}". Write it between [section name]: and [/].',
        "ja": "sectionの外に書かれた文字は使われません:「{quote}」。[section名]: と [/] の間に書いてください。",
        "zh-CN": "写在section之外的文字不会被使用：「{quote}」。请写在 [section名]: 与 [/] 之间。",
        "zh-TW": "寫在section之外的文字不會被使用：「{quote}」。請寫在 [section名稱]: 與 [/] 之間。",
    },
    "wrong": {
        "en": "[{name}] is not a valid section name.",
        "ja": "[{name}] は間違ったsection名です。",
        "zh-CN": "[{name}] 是错误的section名。",
        "zh-TW": "[{name}] 是錯誤的section名稱。",
    },
    "list": {
        "en": "Valid section names: {names}",
        "ja": "使えるsection名: {names}",
        "zh-CN": "可用的section名: {names}",
        "zh-TW": "可用的section名稱: {names}",
    },
}
VALID_SECTION_NAMES = ("character_N", "costume_N", "costume", "gestures", "background",
                       "environment", "composition", "lighting", "other", "lora")
_QUOTE_LIMIT = 40


def _quote(text):
    collapsed = " ".join(str(text).split())
    return collapsed if len(collapsed) <= _QUOTE_LIMIT else collapsed[:_QUOTE_LIMIT] + "…"


def server_section_error(outside_text, wrong_names, language=None):
    """Ayaori Prompt Server のsectionの誤りの文と code。誤りが無ければ (None, None)。例外を出さない。

    1行目からsectionの外の文字の文（あれば）、間違った名前ごとの文、正式名の一覧（間違った名前がある時だけ）。
    間違った名前があれば code は invalid_section_name、外の文字だけなら text_outside_section。
    """
    try:
        names = list(dict.fromkeys(wrong_names or []))
        if not names and not outside_text:
            return None, None
        if language is None:
            language = current_language()
        if language not in LANGUAGES:
            language = "en"
        lines = []
        if outside_text:
            lines.append(_SECTION_PHRASES["outside"][language].replace("{quote}", _quote(outside_text)))
        for name in names:
            lines.append(_SECTION_PHRASES["wrong"][language].replace("{name}", str(name)))
        if names:
            joiner = ", " if language == "en" else "、"
            lines.append(_SECTION_PHRASES["list"][language].replace("{names}", joiner.join(VALID_SECTION_NAMES)))
        key = "server_invalid_section_name" if names else "server_text_outside_section"
        return text(key, language, details="\n".join(lines)), MESSAGES[key]["code"]
    except Exception:  # noqa: BLE001
        return "Ayaori Prompt Server: invalid section (invalid_section_name)", "invalid_section_name"


def _language(language):
    if language is None:
        language = current_language()
    return language if language in LANGUAGES else "en"


def unsupported_model_family(node, family, families, model=None, language=None):
    """未登録のfamilyの文。例外を出さない。"""
    try:
        language = _language(language)
        joiner = ", " if language == "en" else "、"
        if model:
            model_part = f" (model: {model})" if language == "en" else f"（model: {model}）"
        else:
            model_part = ""
        return text(_UNSUPPORTED_MODEL_FAMILY_KEYS[node], language, family=family, model=model_part,
                    families=joiner.join(str(f) for f in families))
    except Exception:  # noqa: BLE001
        return f"{node}: model_family {family!r} is not registered (unsupported_model_family)"


def notice(code, language=None, **params):
    """Selectorのstatusの文。`structure_undetectable`と`load_type_undetectable`の`reason`は
    codeで渡す。例外を出さない。"""
    try:
        language = _language(language)
        if code in _REASON_NOTICES:
            reason = _REASON_ALIASES.get(params.get("reason"), params.get("reason"))
            params = dict(params, reason=_REASONS.get(reason, {}).get(language, str(reason)))
        entry = NOTICES.get(code)
        if not entry:
            return str(code)
        return entry[language].format_map(_KeepMissing(params))
    except Exception:  # noqa: BLE001
        return str(code)


def language_from_locale(locale):
    """ComfyUIの表示言語（`Comfy.Locale`）からAyaoriの言語。合わなければ"en"。"""
    if not isinstance(locale, str):
        return "en"
    value = locale.strip().lower().replace("_", "-")
    if not value:
        return "en"
    if value in ("zh-tw", "zh-hk", "zh-mo") or value.startswith("zh-hant"):
        return "zh-TW"
    if value == "zh" or value.startswith("zh-"):
        return "zh-CN"
    if value == "ja" or value.startswith("ja-"):
        return "ja"
    return "en"


def language_from_settings(settings):
    """`comfy.settings.json`を読んだ値からAyaoriの言語。設定が不正なら`auto`と同じ。"""
    try:
        if not isinstance(settings, dict):
            return "en"
        chosen = settings.get(SETTING_ID)
        if isinstance(chosen, str) and chosen in LANGUAGES:
            return chosen
        return language_from_locale(settings.get(_LOCALE_ID))
    except Exception:  # noqa: BLE001 - 言語の決定は例外を出さない
        return "en"


def _read_settings(user_id):
    import folder_paths
    root = folder_paths.get_public_user_directory(user_id)
    if root is None:
        return None
    with open(os.path.join(root, _SETTINGS_FILE), "r", encoding="utf-8") as handle:
        return json.load(handle)


def current_language(user_id=None):
    """実行中のuserの設定から言語。決められなければ"en"。例外を出さない。"""
    try:
        if user_id is None:
            from .user_scope import resolve_node_execution_user
            user_id = resolve_node_execution_user()
        return language_from_settings(_read_settings(user_id))
    except Exception:  # noqa: BLE001 - user不明、fileが無い・読めない・壊れている
        return "en"




class _KeepMissing(dict):
    """渡されなかった`{名前}`を置き換えずに残す。"""

    def __missing__(self, key):
        return "{" + key + "}"


def english_text(key, **params):
    """英語だけのエラー文（ENGLISH_MESSAGES）にcodeを付けて返す。表示言語で変わらない。例外を出さない。"""
    try:
        entry = ENGLISH_MESSAGES[key]
        try:
            sentence = entry["en"].format_map(_KeepMissing(params))
        except Exception:  # noqa: BLE001 - 置換に失敗したら元の文のまま
            sentence = entry["en"]
        return f"{sentence} ({entry['code']})"
    except Exception:  # noqa: BLE001
        return str(key)


def text(key, language=None, **params):
    """辞書の文に、言語に合わせてcodeを付けて返す。例外を出さない。"""
    try:
        entry = MESSAGES.get(key)
        if not isinstance(entry, dict):
            return str(key)
        if language is None:
            language = current_language()
        if language not in LANGUAGES or not isinstance(entry.get(language), str):
            language = "en"
        try:
            sentence = entry[language].format_map(_KeepMissing(params))
        except Exception:  # noqa: BLE001 - 置換に失敗したら元の文のまま
            sentence = entry[language]
        separator = " " if language == "en" else ""
        return f"{sentence}{separator}({entry['code']})"
    except Exception:  # noqa: BLE001
        return str(key)
