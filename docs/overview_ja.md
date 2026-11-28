<!-- このDocumentは仕様変更など必要に応じて変更すること -->
<!-- markdownlint-disable -->

<a href="../README.md">READMEに戻る</a>

## ノード一覧（28ノード）

| ノード | カテゴリ | 概要 |
|---|---|---|
| **Smart Profile Selector** | utils | モデルごとのプロファイル設定の編集・保存。LoRA テキスト（`<lora:Name:Str,ClipStr>` 形式、負値・3値以上対応）および LoRA Trigger Words の設定に対応。<br>モデル選択時にモデルフォルダ内にある同名の画像ファイルをサムネイル表示 |
| **Smart Preset Editor** | utils | プリセット（presets.json）の管理、新規作成、削除を行う専用エディタ |
| **Smart Profile Manager** | utils | プロファイル読込・適用のメインノード。<br>SMART_PIPE + PROMPT_PIPE + LORA_STACK 出力。入力 LORA_STACK とプロファイル LoRA を統合して出力。LoRA_trigger_words の外部入力（物理接続、または未接続時はワークフロー内の TriggerWord Toggle／LoRA ノードを自動で読み取るワイヤレス）にプロファイルの trigger_words を統合する。ノード上は `input_prompt_type`、ステータス、**🗂 Manager Window** ボタン、trigger word の要約（`LoRA words: 2/3 on`）だけを表示し、プロファイル情報（読み込み中の LoRA を含む）の確認、trigger word の個別の有効/無効の切り替え（プロファイルの trigger word も含め、無効にした語は prompt に入らない）、区切り文字と quality tag の位置の設定はウインドウで行う。`server_prompt` が未接続の間は `input_prompt_type` を Use Server Prompt にできない（Use Positive に固定） |
| **Smart Size Selector** | utils | 画像サイズとバッチ数の管理。latent_type (empty_latent / latent_from_image) 切り替えに対応し、i2i（latent_from_image）接続時は元の画像サイズを 8 倍自動逆算。inpaint_denoise ウィジェットによるパイプ内 denoise 値の上書き機能を搭載 |
| **Smart Prompt Server** | utils | プロンプトの保管庫・管理ノード。単一の **Prompt** 入力枠（`prompt_text`）に**セクション構文**でプロンプトを記述する: `[名前]:`（英数字・`_`・`-`、大文字小文字無視）をテキスト中の任意の位置に書くと、次のマーカーまたは終端マーカー `[/]`（コロン無し、以降は共通部に戻る）までがそのセクションになる。最初のマーカーより前は共通部。同名セクションは出現順に連結。`(tag:1.2)` 強調・`[a:0.5]` スケジューリング・`[tag]` 弱体化・LoRA 構文とは衝突しない。**Negative Prompt** 専用枠（`negative_prompt`）を持つ。**`prompt_input` 入力ピン**（forceInput）で外部テキスト（Smart List Extractor 等）を先頭側に追加でき、ソース間で同名セクションがある場合は **prompt_input 側が優先で丸ごと上書き**される（キャラ差し替え等に使用。ソースは独立にパースされ境界汚染しない）。さらに **`llm_input` 入力ピン**（forceInput、Smart Prompt Generator 用の**置換**入口）と **`Use LLM Input` トグル**を持ち、トグル ON かつ `llm_input` が非空のときは `prompt_text` を丸ごと上書きして Positive のベースにする（トグルの既定は OFF。`llm_input` へ線をつなぐと LLM 出力を使うか確認し、OK で ON、線を外すと OFF に戻る。ON で線がある間（Random_Prompt が Off の時）は `prompt_text` が読み取り専用になり、実際に使った LLM 出力が表示される。手直しは OFF にしてから行う。未保存の `prompt_text` が上書き・消去される操作（LLM 出力への切替、Random_Prompt の ON、Load）の前には確認が出る。OFF の間と Random_Prompt が ON の間は Generator を実行させないため、使わない LLM 出力のために API を呼ばない。OFF 時は `llm_input` を無視して `prompt_text` を使用。ワイヤ接続のまま LLM／非LLM を切替でき、Generator 側のキャッシュ freeze も無傷。`prompt_input` のマージ層はその上に載る。実行時ステータスに `LLM override` 表示）。3階層までのフォルダ・プロンプト名・メモ・サムネイル画像（ドラッグ＆ドロップ対応）をJSON形式で個別に保存・ロード可能。**Random Prompt**（Off / All Folders / Folder 1 / Folder 1+2 / Folder 1+2+3）により指定フォルダ深度からseedベースでランダム選択可能（`prompt_text` が空の場合のみ上書き）。壊れたJSON、セクションが空のプロンプト、構造エラーのあるプロンプトは候補から除外し、件数と理由をステータスとコンソールに表示。`prompt_text` が空で使える候補が無い場合（プロンプト未保存、フォルダ指定違い等）は、探した範囲・除外件数・対処を示してエラー停止する。サンプル画像表示域下の **Open Sample Image Folder** ボタンで画像保存フォルダを OS 標準ファイラで開ける。出力 dict には正式セクション構成（`sections`）、マーカー除去済み全体（`prompt_server_all`）、Negative（`prompt_server_negative`）、`delimiter` を格納。**構造エラー**（未解決の `CHARACTER_N`、キャラクターの無い衣装、セクションの閉じ忘れ等）や**空プロンプト**（正式セクションが1つも無い）の場合は、空のプロンプトを下流へ流さず、原因を示してエラー停止する（停止するのはそのジョブのみ）。**Smart Prompt Server はワークフローに1つだけ**置ける（2つ以上あると実行時にノードIDを示して停止。Bypass／Mute したものは数えない。Smart Profile Manager は複数可）。Smart Profile Manager で `input_prompt_type=true` の場合、Negative 枠が Manager の negative を上書きする（Negative 枠が空の場合は Manager の negative にフォールバック）。**LoRA Stack 入出力**に対応: `prompt_text` / `prompt_input` / `llm_input` 内の LoRA 構文（`<lora:name:weight>`）を自動抽出して入力 `lora_stack` の後ろに結合出力（構文はテキストから除去、相対パス自動解決は Smart List Extractor と同仕様）。ただし `server_prompt` の接続先 Smart Profile Manager が全て `input_prompt_type=Use Positive` の場合、prompt 欄から抽出した LoRA は出力からカットされる（入力 `lora_stack` のパススルー分は維持）。実行時にステータスエリアへセクション数と抽出 LoRA 件数（カット時は `LoRA: cut (n)`）を表示 |
| **Smart Prompt Pipe Receiver** | utils | KSampler 等で使うプロンプト全文の展開。`prompt_pipe` パススルー出力、`prompt (All)`（Manager 結合済み Positive）、`negative_prompt`（Manager 結合済み Negative）の3出力。ウィジェットなし |
| **Smart Prompt Extractor** | utils | `prompt_pipe` からセクションを名前指定で抽出するノード（Receiver を経由せず `prompt_pipe` を直接接続）。`section_names` にカンマ区切りで複数指定可能（指定順に delimiter で結合、大文字小文字無視）。`add_tags_emb` を On にすると、Manager の quality tag＋embedding（Tags+Emb）を `quality_tag_position`（Prefix／Suffix）に従って抽出結果へ結合（抽出結果が空なら空のまま）。出力は `prompt_pipe` パススルー（Extractor どうしの数珠つなぎ用）、`prompt`（抽出結果）、`negative`（Manager 結合済み Negative 全文）、`display_status`（セクション一覧・選択結果・未定義名警告の文字列。Smart Show Anything 等に接続して確認）。未定義名を指定してもエラーにならないフェールソフト設計。部位ごとの detailer 処理へ必要なプロンプトのみ渡す用途を想定 |
| **Smart Prompt Generator (LLM)** | utils | 外部 LLM API（OpenAI 互換 `chat/completions`、`base_url` 切替で OpenAI / Anthropic互換 / Gemini互換 / OpenRouter / ローカルLLM をカバー）にイメージ指示を渡し、**セクション構文付きプロンプト**を生成するノード。`instruction`（＋forceInput `instruction_input`）に作りたい画像を記述し、生成 `prompt`（Positive）を Smart Prompt Server の **`llm_input`** ピンへ接続して使う（成功時は `Random_Prompt` が Off かつ `use_llm_input` が On の接続先 Server の `prompt_text` を一括更新。Server 側の `use_llm_input` の既定は OFF で、線をつないだ時の確認で ON にする。Negative と Memo は変更しない）。negative は生成せず、プロフィール層が担当する。**Protected Declarations** で固定したいキャラクター等の事実を宣言でき、固有名は LLM へ渡さず応答の合成時に復元する。**enabled（LLM Generate）** OFF 時はノード赤色化＋API 非コールで、キャッシュがあれば現在の宣言で再合成する（無ければ `No cached result`）。seed ごとの結果キャッシュ（`cache_capacity` 0〜32、0 で次の実行から無効）と、一回限りの `ignore_cache_once` を持つ（ON で Queue するたびに 1 回だけキャッシュを迂回し、Queue 直後に OFF 表示へ戻る。迂回した実行が失敗しても、再び ON で Queue すれば迂回する）。ノード上は LLM Generate、seed、ignore_cache_once、**状態欄**（API 生成／cache hit／bypass／Off／エラー種別、retry 回数と seed）、**🗂 Generator Window**、**📖 Help** だけで、指示文・接続設定・生成設定・キャッシュ設定・最後の結果はウインドウの「生成」tab で編集・確認する。**reasoning_effort**（thinking 系モデルの思考トークン制御）・**max_retries**（一時エラー 429/5xx を `Retry-After`／`retryDelay` 追従＋指数バックオフで再試行、上限超過は即エラー）に対応。システムプロンプトには、ユーザー領域の**共通の指示**（`instructions/Instruction01.json`〜`Instruction99.json`、JSON の `instruction` 本文）を `common_instruction` で選んで使う。初回は NL 向けの `Instruction01.json` が自動で配置され、モデルごとの書き分けはファイルを増やして行う。ファイルを書き換えると、同じ seed でも次の実行で反映される。共通の指示はウインドウで一覧から選び、本文を確認できる。**API キーはウィジェットに持たせず**サーバー側（`api_keys.json`）に保管し、ウインドウの「API key」tab で登録・削除する（入力は伏せ字、保存済みのキーはブラウザへ返さず表示もしない。環境変数フォールバックあり）。Generator は prompt を保存しない（保存は Smart Prompt Server の Save だけ） |
| **Smart Profile Pipe Receiver** | utils | SMART_PIPE から通常パラメータ (steps/cfg/sampler/scheduler/denoise) を展開（※プロンプト関連出力は削除） |
| **Opt Smart Profile Pipe Receiver** | utils | SMART_PIPE からオプショナルパラメータ (opt_steps/opt_cfg 等) を展開（※プロンプト関連出力は削除） |
| **Smart Model Sampling (Auto)** | utils | モデルアーキテクチャを自動判別し適切な sampling を適用 |
| **Smart Scale Auto-Calc** | custom_utils | アップスケール・ダウンスケール（downscale_ratio）後の解像度、最適タイルサイズ, パディングを自動計算 |
| **Smart Multi Seed Modifier** | utils | 1つの入力seedから3つの異なるseedを生成。各出力に個別の action（add/sub/none）と modifier_value を設定可能。control_before/after_generate対応 |
| **Smart Text** | utils | テキスト内にコメントを記載可能。<br>出力時に `#` `//` `/* */` コメントと空行を除去し、カンマ・改行・縦パイプ等の重複や余分な空白を綺麗にクリーンアップするテキストクリーナー（デリミタ共通仕様） |
| **Smart Text Concat** | utils | 3系統のテキスト（`text1`〜`text3`）を入力された順に `, ` で結合し、不要なデリミタや空白をクリーンアップして出力するノード。テキストエリアウィジェットは非表示で、入力ピン接続のみに対応（デリミタ共通仕様） |
| **Smart Image Saver** | image | SMART_PIPE からメタデータを取得し、PNG/JPEG/WebP 形式で保存。<br>ローカルパスを自動秘匿するプライバシー保護スイッチを搭載 |
| **Smart Lazy Switch 4 (Any)** | custom_routing | 厳密な遅延評価で未使用ブランチをスキップするスイッチ |
| **Smart Lazy Switch 3x3 (Any)** | custom_routing | 3グループ（各3入力）の切り替え。グループ1,2はピン1の入力必須、グループ3は使用時のみピン1入力必須 |
| **Smart Lazy Switch 2x3 (Any)** | custom_routing | Bool値で2グループを切り替え。両グループともピン1の入力必須 |
| **Smart Pipe Combiner** | custom_routing | SMART_PIPE に外部データ (cargo_1~3) を同梱 |
| **Smart Pipe Hub** | custom_routing | SMART_PIPE から cargo_1~3 を取り出す |
| **Smart Set Value On Boolean** | utils/conditional | Booleanの入力に応じて、指定した値（True時/False時）を `INT`, `FLOAT`, `STRING` の3系統で動的に切り替えて出力するノード |
| **Smart Convert Value To Boolean** | utils/conditional | あらゆる数値型（INT, FLOAT 等）の入力値と基準値を指定した比較演算子（`==`, `!=`, `>`, `<`, `>=`, `<=`）で判定し、結果を Boolean として出力するノード。等値比較時には浮動小数の演算誤差を考慮した判定（`1e-9`）を行う |
| **Smart Show Anything** | utils/conditional | あらゆる型（FLOAT, BOOLEAN, INT, STRING 等）を接続でき、その値を画面上にデバッグ表示するノード。入力された値はそのまま下流へパススルー出力されます |
| **Smart List** | utils/conditional | 複数行テキストから `---` 行で区切られた `[リスト番号]:\nテキスト` 形式のリストを検出し、コメント除去・デリミタクリーンアップ後のテキストを出力するノード。検出結果はノード上部に表示されます |
| **Smart List Extractor** | utils/conditional | リスト文字列から指定番号またはランダムで項目を抽出。**Ignore Number**（カンマ区切りでランダム対象外番号を指定、全除外時はフェールセーフで全対象に戻す）を搭載。LoRA構文（`<lora:name:weight>`）の自動検出・LORA_STACK出力、相対パス自動解決に対応。LoRA構文はスイッチ状態に関わらず常にテキストから除去され、`No LoRA Output` 時は LoRA を完全カット（下流での再抽出を防止、ステータスに `LoRA: cut (n)` 表示） |
| **Smart VAE Selector** | utils/conditional | 外部ロードや内蔵 VAE の切り替え・フォールバックを制御するノード。`use_internal_vae=True` の時は内蔵 VAE を優先（無ければ外部 VAE にフォールバック）、`False` の時は外部 VAE を優先（強制上書き）して出力。どちらの接続も存在しない場合はエラーで停止する安全設計 |
| **Smart Wire Breaker** | utils/conditional | ワイヤー途中に挟んで接続を遮断するスイッチノード。any型の `input_1〜2` / `output_1〜2` の2系統を単一スイッチで一括遮断（model+clip 等の同時遮断に対応）。OFF 時の動作を `off_mode` で選択: **Block Downstream** は下流の実行をサイレント停止（required ピンにも使用可、上流の評価も抑制）、**Revert to Widget** は下流ノードを未接続と同じ状態にして自身のウィジェット値で実行させる（ピン化したテキスト枠の元の値に戻す用途。ウィジェット化されていない required ピンはパススルーにフォールバック）。OFF 時はノード色が赤系に変化 |


> **⚠️ Smart Pipe Combiner 使用時の注意 (同梱Pipeの数珠つなぎについて)**
> `smart_pipe` の仕様上、複数の `Smart Pipe Combiner` を一筆書きのように数珠つなぎ（直列に接続）して `cargo` を追加していくと、エラーが発生する可能性があります。
> 同梱したい外部パイプやデータが複数ある場合は、1つの `Smart Pipe Combiner` にある3つの入力ピン（`cargo_1`〜`cargo_3`）にまとめて入力するか、他の統合ノードを用いて事前にデータを束ねてから入力してください。

## ファイル構成

```
ComfyUI_SmartProfileManager/
├── __init__.py                  # パッケージエントリポイント
├── utils.py                     # 共通ユーティリティ・定数定義
├── api.py                       # WebSocket / Web API ルート定義
├── nodes_profile.py             # プロファイル管理ノード群
├── nodes_model.py               # モデル制御・サンプリングノード群
├── nodes_pipe.py                # パイプ・ルーティングノード群
├── nodes_utility.py             # 各種ユーティリティノード群
├── nodes_generator.py           # LLM プロンプト生成ノード
├── instructions/                # Generator の共通の指示の配布元 (Instruction01.json)
├── web/
│   └── js/
│       ├── smart_profile_manager.js    # フロントエンド UI 拡張
│       └── smart_prompt_generator.js   # LLM 生成ノードの UI 拡張
└── README.md
```

## プロファイル保存場所

```
{ComfyUI}/user/default/ComfyUI_SmartProfileManager/presets.json  (正規表現パターン)
{model_directory}/{model_name}_SPsettings.json                 (サイドカー)
{ComfyUI}/user/default/ComfyUI_SmartProfileManager/prompts/{Folder_1}/{Folder_2}/{Folder_3}/{prompt_name}.json (プロンプト)
{ComfyUI}/user/default/ComfyUI_SmartProfileManager/prompts/image/{prompt_name}.{ext}           (プロンプトサムネイル)
```

- **サイドカー JSON** が優先。なければ `presets.json` から正規表現マッチで検索
- プロファイルには `steps`, `cfg`, `denoise`, `sampler_name`, `scheduler`, `opt_*`, `model_sampling_method`, `zsnr`, `*_shift`, `target_resolutions`, `positive/negative_quality_tag`, `lora_text`, `lora_trigger_words`, `memo` 等を保存
- プロンプトは `{prompt_name}.json`（JSON v2）に `schema_version`（2）、`model_family`、`content_rating`（`sfw`／`nsfw`）、`delimiter`（`model_family` から導出した正式値）、`sections`（セクション構文を解析した `{section 名: {"text": 本文}}`）、`negative_prompt`、`memo` を保存する。folder 名と prompt 名、サムネイルは JSON に入れない（サムネイルは同名の画像ファイル）。読込時は全項目を検証し、不正なら Server の欄を一切変えない。`prompts` 全体で同名（大文字小文字を区別しない）のファイルは保存不可。`schema_version` の無い旧形式は Server では読み込まず、Legacy Prompt Loader で扱う。

## SMART_PIPE データ構造

`SMART_PIPE` は **Smart Profile Manager だけが生成する** Python dict で、管理領域をトップレベルの namespace に分けて持ちます（schema version 2）。旧来の flat なキー（`steps`、`cfg`、`positive`、`empty_latent`、`seed` 等）は廃止しており、互換の読み替えはしません。

```python
{
    "_smart_pipe": {...},    # 管理情報（schema_version、pipe_id、revision、writers、integrity）
    "profile": {...},        # model 以外の不変なプロファイル設定（解像度候補 resolutions.targets 等）
    "models": {...},         # models.primary: selected_path、display_name、architecture、model_family、variant、capabilities
    "sampling": {...},       # presets（base と options の steps/cfg/sampler/scheduler/denoise）、model（要求した model sampling）、applied（実際に適用した方式と shift）
    "size": {...},           # 初期生成へ投入したサイズ（width、height、batch_size、latent_type、source、swapped、denoise_override）
    "scale": {...},          # Smart Scale Auto-Calc の結果（upscale / downscale の width、height、ratio）
    "manager_prompt": {...}, # Manager が出力した時点の positive と negative だけ（Saver が人間向け prompt として参照）
    "loras": {...},          # stack（[(path, model_str, clip_str), ...]）、trigger_words、entries（予約）
    "_cargo_1": ...,         # Smart Pipe Combiner で同梱する任意データ（3 スロット）
    "_cargo_2": ...,
    "_cargo_3": ...,
}
```

- **更新できるノードと領域は決まっている**: Manager は `profile`、`models.primary`、`sampling.presets`、`sampling.model`、`manager_prompt`、`loras` を作る。Smart Size Selector は `size`、Smart Model Sampling は `sampling.applied`、Smart Scale Auto-Calc は `scale`、Smart Pipe Combiner は指定した cargo スロットだけを更新する。Receiver、Hub、Saver は読むだけ。
- **破損の検出**: 各ノードは中身を読む前に schema、型、checksum（SHA-256。cargo は対象外）を検証し、不一致なら自動修復せずエラーで停止する。偶発的な破損の検出が目的で、改竄への防御ではない。
- LATENT 本体は SMART_PIPE に入れず、独立した wire で運ぶ。seed も入れない。
- context prompt（Tags+Embeddings）と section 情報は SMART_PIPE ではなく、次の `PROMPT_PIPE` で運ぶ。

## PROMPT_PIPE データ構造

`PROMPT_PIPE` は Smart Profile Manager が出力する prompt 専用の pipe で、KSampler の初期生成と Detailer 等の後段処理へ、用途ごとに必要な部分を取り出せる形で届けます。Smart Prompt Pipe Receiver と Smart Prompt Extractor は内容を変更しません。

| key | 内容 | 主な用途 |
|---|---|---|
| `positive` | Manager が結合した positive（quality tag、embedding、LoRA trigger word、本文） | KSampler の初期生成 |
| `negative` | Manager が結合した negative（quality tag、embedding、本文） | KSampler の初期生成、Detailer |
| `server_sections` | Server の section 構成（`{section 名: 本文}`）。Server 未接続なら空 | Detailer ごとに必要な section を選ぶ（Extractor） |
| `server_delimiter` | Server の delimiter（model_family から導出）。Server 未接続なら Manager の delimiter | section 本文や Tags+Emb の結合 |
| `context_positive` | positive 側の quality tag と embedding だけ（Tags+Emb） | Extractor が section 本文へ結合する部品 |
| `context_negative` | negative 側の quality tag と embedding だけ | Manager が negative を組み立てた部品（Detailer の negative は `negative` 全文を使う） |
| `quality_tag_position` | `Prefix` または `Suffix` | Tags+Emb を結合する位置 |
| `LoRA_trigger_words` | Manager で有効な LoRA trigger word | `positive` へ結合済み。Detailer では使わない |

## API エンドポイント

user 領域を使う route は、request の user をサーバー側で確定し、client から渡された user ID は使わない。path や例外の本文は client へ返さない。

| メソッド | パス | 概要 |
|---|---|---|
| GET | `/smart_profile/load?ckpt_name=...` | モデルプロファイル（サイドカー JSON）の読み込み。無ければ preset へ fallback |
| POST | `/smart_profile/save` | モデルプロファイル（サイドカー JSON）の保存 |
| POST | `/smart_profile/save_preset` | presets.json へ正規表現パターンの preset を保存 |
| GET | `/smart_profile/load_preset_by_name?preset_name=...` | preset を名前で読み込み |
| GET | `/smart_profile/list_presets` | preset の一覧 |
| POST | `/smart_profile/rename_preset` | preset の名前変更 |
| POST | `/smart_profile/delete_preset` | preset の削除 |
| GET | `/smart_profile/thumbnail?ckpt_name=...` | モデルのサムネイル検索 |
| GET | `/smart_profile/view_thumbnail?ckpt_name=...&filename=...` | モデルのサムネイル配信 |
| GET | `/smart_profile/list_prompts` | 保存 prompt の folder と prompt の一覧 |
| GET | `/smart_profile/load_prompt?folder_layer_1=...&folder_layer_2=...&folder_layer_3=...&prompt_name=...` | 保存 prompt（JSON v2）の読込。全項目を検証してから返す |
| POST | `/smart_profile/save_prompt` | 保存 prompt の新規保存・上書き・folder 移動（Server の Save ボタンだけが使う。同名禁止） |
| POST | `/smart_profile/prompt_saved_state` | Server の欄が読込元ファイルの保存内容と同じか（`saved` だけを返す）。上書き前の確認に使う |
| POST | `/smart_profile/delete_prompt` | 保存 prompt とサムネイルの削除 |
| POST | `/smart_profile/delete_prompt_thumbnail` | prompt を残してサムネイルだけを削除 |
| GET | `/smart_profile/prompt_thumbnail?prompt_name=...` | prompt のサムネイルのファイル名を解決 |
| POST | `/smart_profile/save_prompt_image` | サムネイル画像の登録（長辺 384px へ縮小し、metadata を除去） |
| GET | `/smart_profile/view_prompt_thumbnail?filename=...` | prompt のサムネイル画像の配信 |
| POST | `/smart_profile/open_prompt_image_folder` | サムネイル画像の folder を OS 標準のファイラで開く |
| GET | `/smart_profile/model_family_delimiter?model_family=...` | model family の正式 delimiter |
| GET | `/smart_profile/guide_help` | Generator の help（Classification Guide と Editing Help）の表示データ |
| GET | `/smart_profile/generator_instructions` | 共通の指示（`instructions/Instruction01〜99.json`）の一覧（初回は配布元を配置） |
| GET | `/smart_profile/generator_instruction?name=...` | 共通の指示 1 件の本文と label |
| GET | `/smart_profile/llm_providers` | API key を登録済みの provider の一覧（名前と保存元だけ。key は返さない） |
| POST | `/smart_profile/llm_save_key` | provider の API key を保存（保存後も key は返さない） |
| POST | `/smart_profile/llm_delete_key` | provider の API key を削除 |
| GET | `/smart_profile/llm_generated` | 旧 Generator の Save Prompt 用（v2 では常に「結果なし」を返す） |

## Smart Image Saver ファイル名フォーマット

`format_1` ~ `format_5` に以下の予約語またはリテラル文字列を指定:

| 予約語 | 展開結果 |
|---|---|
| `date` | `2025-05-05` |
| `time` | `193000` |
| `model` | モデルファイル名（拡張子なし） |
| `counter` | 自動連番 (00001〜) |
| `seed` | シード値 |
| `steps` | ステップ数 |
| `cfg` | CFG 値 |
| `sampler` | サンプラー名 |
| `scheduler` | スケジューラ名 |
| `width` | 画像幅 |
| `height` | 画像高さ |
| `upscale_ratio` | アップスケール倍率 |

`/` を指定するとサブフォルダを作成。`filename_format` 入力ピンでフォーマット文字列を直接指定も可能。
