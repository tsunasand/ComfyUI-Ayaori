## English

### What is a profile

A profile collects the settings for each model (loading, classification, sampling, resolution, quality tag, LoRA, memo). It is saved in the same folder as the model as `<model name>_ayaprofile.json`, and is loaded automatically when you choose the model.

At generation, the profile runs with the values currently in the settings of Ayaori Profile Selector (including unsaved changes). Pressing Save stores the values in the settings.

When a model is deleted (for example with LoRA Manager), its profile may be left behind. Press "Find orphan profiles" on the Profile tab to list the profiles (`*_ayaprofile.json`) whose model file cannot be found. Check the ones to remove and press "Delete selected" to delete only those profiles. Images and other files with the same name, such as those created by other custom nodes, are not deleted. A deleted profile cannot be restored.

### Minimum steps

1. Choose the model with the node's `ckpt_name`
2. Open the window with "Open Profile Window", and choose `model_family` in the classification section
3. If the file contains no VAE or text encoder (such as a file with only the diffusion model), choose the text encoder, `text_encoder_type` and VAE in the loading section
4. Press "Save"

Except in the case of step 3, settings other than model_family work at their defaults. Enter any you need. Hover over a setting name to see its description.

### Settings

| Item | Description |
|---|---|
| Loading | How the model is loaded, and loading of an external text encoder and VAE |
| Classification | `model_family`, the prompt delimiter, variant (shown only, cannot be edited) |
| sampling | The basic sampling settings (steps, cfg, denoise, sampler, scheduler) |
| opt sampling | Optional sampling settings. To get them, select the items starting with `opt_` (such as `opt_steps`) in Ayaori Settings Receiver. Intended for hires fix, detailers and the like. |
| model sampling | The training/prediction method used when generating an image from noise |
| Resolution | Image sizes recommended for the model, made selectable in Ayaori Size Selector. Enter one "width x height" per line. |
| quality tag | Positive and negative quality tags added to the prompt. Whether they go before or after the prompt is chosen in Ayaori Control Center. |
| LoRA | LoRAs applied through Ayaori LoRA Loader when the model is used, and their trigger words. Other LoRAs are applied with a LoRA loader placed after Ayaori LoRA Loader, and their trigger words are added to the prompt outside Ayaori. Do not put the same LoRA in both, or it is applied twice. |
| memo | A free memo. Not used for generation. |

### About the loading settings

Ayaori Profile Selector only records the settings; it does not load the model. Load the model with a Loader node (Load Checkpoint, Load Diffusion Model, etc.), choosing the same values. However, a combination that cannot be loaded (diffusion_model without a text encoder or VAE, etc.) stops generation when Ayaori Profile Selector runs, and the status shows how to fix it.

When you choose a model without a profile, `load_type` is determined from the model's internal information. A `checkpoint` model usually includes the VAE and text encoder, but a `diffusion_model` model needs the VAE and text encoder set separately. For a model without a profile, the text encoder and VAE return to their defaults (None), so set them again when you choose `diffusion_model`.

### About the model sampling settings

Which "Model sampling" settings apply depends on the model. Ayaori Profile Selector detects the kind of sampling from the model's structure and makes the settings the model does not use unavailable. The values of unavailable settings are still saved, but they are not used for generation.

- SD1.5, SDXL, etc.: `model_sampling_method`, `zsnr`
- Anima, SD3, Z-Image, etc.: `shift`
- Flux, Chroma, Qwen-Image, etc.: `flux_max_shift`, `flux_base_shift`
- `clip_skip`: used by models whose text encoder is CLIP only

For a model whose kind cannot be detected (nunchaku, etc.), all the settings are available. Settings whose model sampling could not be determined are shown in red, and Ayaori Profile Selector stops when run until you check and reselect their values or save the profile. Each setting starts at the model's default. Presets do not store the model sampling settings.

### family, structure and variant

- **family** (`model_family`): a group of models that share the model structure and the way of writing prompts (e.g. illustrious, anima). For example, Illustrious and Pony are both built on SDXL, but their quality tags and way of writing prompts differ, so they are classified as separate families. You register a family (in the classification section, "Register family") and choose it when using it. Ayaori Prompt Server stops and does not generate when run with a family that is not registered.
- **structure**: the classification by the structure of the model file (e.g. SDXL, Anima). ComfyUI detects it from the file. If you set the structure when registering a family, choosing a model with a different structure is checked and the status shows that the structure differs.
- **variant**: a derived model with the same structure but a different number of layers, etc. (e.g. Anima base, 2.9B, 3.8B). It is detected automatically from the file, so you do not need to enter it. When a derived model that has not been seen before is loaded, the status shows it and you can give it a new name and register it.

### preset and preset sets

When you choose a model that has no profile of its own in Ayaori Profile Selector, the preset that matches the model is loaded automatically from the currently selected preset set.

- A preset set is a collection of presets for a purpose. Choose which preset set to use with the node's `preset_set`
- A preset name is a regular expression matched against the model name (including the folder). Upper and lower case are not distinguished. For example, a preset named `anima` matches every model whose name contains `anima`
- The presets are checked from the top of the preset set, and the first one that matches is applied
- In the "Presets" tab, you can save the current values as a preset and load a saved preset
- When you add a model of the same family, such as another version, you can copy the values of the original model's profile with "Copy from another profile" on the "Profile" tab. `ckpt_name`, the model sampling settings and `memo` are not copied. Copying alone does not save anything, so check the values and then press "Save"

### Ayaori Size Selector

The choices for `resolution_select` in Ayaori Size Selector are read from the resolution values of the Ayaori Profile Selector upstream on the same `ayaori_pipe`. Only one Ayaori Profile Selector can be connected to one `ayaori_pipe` (a form that switches between them with a switch, etc. also stops at run time). To use two kinds of models in the same workflow, place a Ayaori Profile Selector, Ayaori Control Center and Ayaori Size Selector for each model. To use an image size other than the profile's, set Ayaori Size Selector's `use_profile_resolution` to `Local`, and set it with `local_preset_select` or `width` and `height`.

## 日本語

### profileとは

profileは、modelごとの設定（読込、分類、sampling、解像度、quality tag、LoRA、memo）をまとめたものです。modelと同じfolderに`<model名>_ayaprofile.json`として保存し、modelを選ぶと自動で読み込まれます。

生成時のprofileは、Ayaori Profile Selectorの設定項目に現在入っている値（保存していない変更も含む）で実行されます。保存を押すと、設定項目に入っている値を設定として保存します。

modelをLoRA Manager等で削除すると、profileだけが残ることがあります。「プロファイル」tabの「孤立profileを検索」を押すと、model本体が見つからないprofile（`*_ayaprofile.json`）を一覧で表示します。チェックを入れて「選択したprofileを削除」を押すと、選択したprofileだけを削除します。同じ名前の画像や、他のカスタムノードで作成されたfile等は削除しません。削除したprofileは元に戻せません。

### 最小の手順

1. ノードの`ckpt_name`でmodelを選ぶ
2. 「Open Profile Window」でウインドウを開き、分類の設定で`model_family`を選ぶ
3. fileにVAEやtext encoderが含まれていない場合（diffusion modelだけのfile等）は、読込の設定でtext encoder、`text_encoder_type`、VAEを選ぶ
4. 「保存」を押す

手順3の場合を除き、model_family以外の設定項目は既定値のままでも動作します。必要な項目があれば入力してください。設定項目名の上にマウスを乗せると、その設定項目の説明が表示されます。

### 設定項目の説明

| 項目 | 解説 |
|---|---|
| 読込 | modelの読み込み、外付けのtext encoderとVAEの読み込み |
| 分類 | `model_family`、promptの区切り、variant（表示のみで編集できません） |
| sampling | 基本のsampling設定（steps、cfg、denoise、sampler、scheduler） |
| opt sampling | オプションのsampling設定。Ayaori Settings Receiverで`opt_`の付いた項目（`opt_steps`等）を選ぶと、取り出すことが出来ます。hires fixやdetailer等で使用することを想定しています |
| model sampling | ノイズから画像を生成する際に使用される、学習・予測の方式です |
| 解像度 | モデルごとに推奨される画像サイズを、Ayaori Size Selectorで選択できるようになります。1行ごとに「幅x高さ」を1つずつ入力します |
| quality tag | promptに追加するpositiveとnegativeのquality tag。promptの前に追加するか後ろに繋げるかはAyaori Control Centerで選択します |
| LoRA | model使用時にAyaori LoRA Loaderで適用されるLoRAと、そのtrigger word。ほかのLoRAはAyaori LoRA Loaderの後ろに置いたLoRAのLoaderで適用し、そのtrigger wordはAyaoriの外でpromptに足します。同じLoRAを両方に入れると二重に効くので、入れないでください。 |
| memo | 自由なメモ。生成には使いません |

### 読込の設定項目について

Ayaori Profile Selectorは設定値を記録するのみで、modelは読み込みません。modelの読み込みは、各Loaderノード（Load Checkpoint、Load Diffusion Model等）で、同じ設定値を選んで行ってください。ただし、組み合わせが読めない設定（`diffusion_model`でtext encoderやVAEが無い等）は、Ayaori Profile Selectorの実行時に生成が停止し、ステータスに修正方法を表示します。

profileの無いmodelを選ぶと、`load_type`はmodelの内部情報から判定されます。`checkpoint`型のmodelには、通常VAEとtext encoderが同梱されていますが、`diffusion_model`型のmodelは別にVAEとtext encoderの設定が必要です。profileの無いmodelでは、text encoderとVAEは既定値（None）に戻るため、`diffusion_model`選択時は設定し直す必要があります。

### サンプリングの方式の設定項目について

「サンプリングの方式」の設定項目は、modelによって設定が違います。Ayaori Profile Selectorはmodelの構造からサンプリングの種類を判定し、使わない設定項目を設定不可にします。設定不可の設定項目も値は保存されますが、生成には使われません。

- SD1.5、SDXL系等: `model_sampling_method`、`zsnr`
- Anima、SD3、Z-Image等: `shift`
- Flux、Chroma、Qwen-Image等: `flux_max_shift`、`flux_base_shift`
- `clip_skip`: text encoderがCLIPだけのmodelで使用します

種類を判定できないmodel（nunchaku等）では、全部の設定項目が使える状態になります。サンプリングの方式を判定できなかった設定項目は赤く表示され、値を確かめて選び直すか、profileを保存するまで、Ayaori Profile Selectorの実行は止まります。各設定項目の初期値はmodelの既定値です。presetには、サンプリングの方式の設定項目は保存されません。

### familyと構造とvariantの違い

- **family**（`model_family`）: modelの構造とpromptの書き方が共通するmodelのまとまりです（例 illustrious、anima）。例えば同じSDXLの作りでも、IllustriousとPonyではquality tagやpromptの書き方が違うため、別のfamilyとして分類しています。familyはユーザーが登録し（分類の設定の「familyを登録」）使用時に選択します。Ayaori Prompt Serverは、登録されていないfamilyで生成が実行された場合、停止し生成を行いません。
- **構造**: modelのfile（例 SDXL、Anima）の構造ごとの分類です。ComfyUIがfileから判定します。familyの登録時に構造を設定しておくと、違う構造のmodelを選んだ際に照合し、構造が違うことをステータスに表示します。
- **variant**: 同じ構造で層数などが違う派生modelです（例 Animaのbase、2.9B、3.8B）。fileから自動で判定するため、ユーザーが入力する必要はありません。見たことのない派生modelが読み込まれた際はステータスに表示し、新たに名前を付けて登録することができます。

### presetとプリセット集

Ayaori Profile Selectorで個別のprofileの無いmodelを選んだ際は、現在選択されているプリセット集の中から、そのmodelに当てはまるプリセットを自動で読み込みます。

- プリセット集は、用途ごとにプリセットをまとめたものです。ノードの`preset_set`で、どのプリセット集を使用するかを選択します
- プリセット名は、model名（folderを含む）に当てる正規表現です。大文字と小文字は区別しません。例えば`anima`という名前のプリセットは、名前に`anima`を含む全てのmodelが該当します
- プリセット集の上から順に照合し、最初に該当したプリセットが適用されます
- 「プリセット」tabで、現在の値をプリセットとして保存したり、保存されたプリセットを読み込むことができます
- バージョン違いなど、同じ family のmodelを足した時は、「プロファイル」tabの「ほかのprofileからコピー」で、元のmodelのprofileの値をコピーできます。`ckpt_name`、サンプリングの方式の設定項目、`memo` はコピーしません。コピーしただけでは保存されないので、値を確かめてから「保存」を押してください

### Ayaori Size Selectorとの関係

Ayaori Size Selectorの`resolution_select`の候補は、同じ`ayaori_pipe`の上流にあるAyaori Profile Selectorの解像度の値から読み込まれます。1本の`ayaori_pipe`につなげるAyaori Profile Selectorは1つだけです（switch等で切り替える形も実行時に停止します）。2種類のmodelを同じworkflowで使う時は、modelごとにAyaori Profile Selector、Ayaori Control Center、Ayaori Size Selectorを置いてください。profileとは別の画像サイズを使う場合は、Ayaori Size Selectorの`use_profile_resolution`を`Local`にして、`local_preset_select`か`width`・`height`で設定してください。

## 简体中文
### 什么是profile

profile汇总了每个model的设置（加载、分类、sampling、分辨率、quality tag、LoRA、memo）。它以`<model名>_ayaprofile.json`保存在与model相同的folder中，选择model时会自动加载。

生成时，profile按Ayaori Profile Selector的设置项中当前的值（包括未保存的修改）运行。按下保存，会将设置项中的值保存为设置。

使用LoRA Manager等删除model后，可能只留下profile。在「配置」tab中点击「查找孤立profile」，会列出找不到model文件的profile（`*_ayaprofile.json`）。勾选后点击「删除所选」，只会删除所选的profile。同名的图片、其他custom node创建的file等不会被删除。删除的profile无法恢复。

### 最少步骤

1. 用节点的`ckpt_name`选择model
2. 用「Open Profile Window」打开窗口，在分类设置中选择`model_family`
3. file中不含VAE或text encoder时（例如只有diffusion model的file），在加载设置中选择text encoder、`text_encoder_type`和VAE
4. 按「保存」

除步骤3的情况外，model_family以外的设置项保持默认值也能运行。如有需要的项目请输入。把鼠标放在设置项名称上，会显示该设置项的说明。

### 设置项的说明

| 项目 | 说明 |
|---|---|
| 加载 | model的加载、外置text encoder和VAE的加载 |
| 分类 | `model_family`、prompt分隔符、variant（只显示，不能编辑） |
| sampling | 基本的sampling设置（steps、cfg、denoise、sampler、scheduler） |
| opt sampling | 可选的sampling设置。在Ayaori Settings Receiver中选择带`opt_`的项目（如`opt_steps`）即可取出。设想用于hires fix、detailer等 |
| model sampling | 从噪声生成图像时使用的训练・预测方式 |
| 分辨率 | 可在Ayaori Size Selector中选择该model推荐的图像尺寸。每行输入一个「宽x高」 |
| quality tag | 添加到prompt的positive和negative的quality tag。添加在prompt前面还是后面，在Ayaori Control Center中选择 |
| LoRA | 使用model时通过Ayaori LoRA Loader应用的LoRA及其trigger word。其他LoRA用放在Ayaori LoRA Loader之后的LoRA Loader应用，其trigger word在Ayaori之外添加到prompt中。请不要在两边放入同一个LoRA，否则会被应用两次。 |
| memo | 自由的备忘。不用于生成 |

### 关于加载的设置项

Ayaori Profile Selector只记录设置值，不加载model。请在各Loader节点（Load Checkpoint、Load Diffusion Model等）中选择相同的设置值来加载model。但是，无法加载的组合（`diffusion_model`没有text encoder或VAE等）会在Ayaori Profile Selector运行时停止生成，并在状态中显示修改方法。

选择没有profile的model时，`load_type`会根据model的内部信息判定。`checkpoint`型的model通常同捆了VAE和text encoder，而`diffusion_model`型的model需要另外设置VAE和text encoder。没有profile的model，text encoder和VAE会恢复为默认值（None），因此选择`diffusion_model`时需要重新设置。

### 关于模型采样的设置项

「模型采样」的设置项因model而异。Ayaori Profile Selector根据model的结构判定采样的种类，并将不使用的设置项设为无法设置。无法设置的设置项的值仍会保存，但不会用于生成。

- SD1.5、SDXL系等: `model_sampling_method`、`zsnr`
- Anima、SD3、Z-Image等: `shift`
- Flux、Chroma、Qwen-Image等: `flux_max_shift`、`flux_base_shift`
- `clip_skip`: 用于text encoder只有CLIP的model

无法判定种类的model（nunchaku等）的所有设置项都可以设置。无法判定模型采样的设置项会显示为红色，在确认并重新选择其值或保存profile之前，Ayaori Profile Selector的运行会停止。各设置项的初始值为model的默认值。preset不保存模型采样的设置项。

### family、结构和variant的区别

- **family**（`model_family`）：model结构和prompt写法相同的一组model（例 illustrious、anima）。例如同样是SDXL的结构，Illustrious和Pony的quality tag和prompt写法不同，因此分类为不同的family。family由用户注册（分类设置的「注册family」），使用时选择。Ayaori Prompt Server在以未注册的family运行生成时会停止，不进行生成。
- **结构**：按model的file（例 SDXL、Anima）的结构进行的分类。由ComfyUI从file判定。在注册family时设置结构，选择结构不同的model时会进行对照，并在状态中显示结构不同。
- **variant**：结构相同但层数等不同的派生model（例 Anima的base、2.9B、3.8B）。从file自动判定，用户无需输入。加载了未见过的派生model时会在状态中显示，可以为其命名并注册。

### preset和预设集

在Ayaori Profile Selector中选择没有单独profile的model时，会从当前选择的预设集中，自动加载适用于该model的预设。

- 预设集是按用途汇总的预设。用节点的`preset_set`选择使用哪个预设集
- 预设名是匹配model名（包括folder）的正则表达式。不区分大小写。例如名为`anima`的预设，适用于名称中包含`anima`的所有model
- 从预设集的上方依次对照，应用最先匹配的预设
- 在「预设」tab中，可以将当前的值保存为预设，或加载已保存的预设
- 添加同一family的model（例如其他版本）时，可以在「配置」tab中点击「从其他profile复制」，复制原model的profile设置值。`ckpt_name`、模型采样的设置项和`memo`不会被复制。仅复制不会保存，请确认值后点击「保存」

### 与Ayaori Size Selector的关系

Ayaori Size Selector的`resolution_select`的候选，从同一`ayaori_pipe`上游的Ayaori Profile Selector的分辨率值读取。一条`ayaori_pipe`只能连接一个Ayaori Profile Selector（用switch等切换的形式也会在运行时停止）。在同一workflow中使用两种model时，请为每个model分别放置Ayaori Profile Selector、Ayaori Control Center和Ayaori Size Selector。要使用与profile不同的图像尺寸时，请将Ayaori Size Selector的`use_profile_resolution`设为`Local`，并用`local_preset_select`或`width`・`height`设置。

## 繁體中文
### 什麼是profile

profile彙整了每個model的設定（載入、分類、sampling、解析度、quality tag、LoRA、memo）。它以`<model名稱>_ayaprofile.json`儲存在與model相同的folder中，選擇model時會自動載入。

產生時，profile依Ayaori Profile Selector的設定項目中目前的值（包括未儲存的變更）執行。按下儲存，會將設定項目中的值儲存為設定。

使用LoRA Manager等刪除model後，可能只留下profile。在「設定檔」tab中點擊「尋找孤立profile」，會列出找不到model檔案的profile（`*_ayaprofile.json`）。勾選後點擊「刪除所選」，只會刪除所選的profile。同名的圖片、其他custom node建立的file等不會被刪除。刪除的profile無法復原。

### 最少步驟

1. 用節點的`ckpt_name`選擇model
2. 用「Open Profile Window」開啟視窗，在分類設定中選擇`model_family`
3. file中不含VAE或text encoder時（例如只有diffusion model的file），在載入設定中選擇text encoder、`text_encoder_type`和VAE
4. 按「儲存」

除步驟3的情況外，model_family以外的設定項目維持預設值也能執行。如有需要的項目請輸入。將滑鼠移到設定項目名稱上，會顯示該設定項目的說明。

### 設定項目的說明

| 項目 | 說明 |
|---|---|
| 載入 | model的載入、外接text encoder和VAE的載入 |
| 分類 | `model_family`、prompt分隔符號、variant（只顯示，不能編輯） |
| sampling | 基本的sampling設定（steps、cfg、denoise、sampler、scheduler） |
| opt sampling | 選用的sampling設定。在Ayaori Settings Receiver中選擇帶`opt_`的項目（如`opt_steps`）即可取出。設想用於hires fix、detailer等 |
| model sampling | 從雜訊產生圖像時使用的訓練・預測方式 |
| 解析度 | 可在Ayaori Size Selector中選擇該model建議的圖像尺寸。每行輸入一個「寬x高」 |
| quality tag | 加到prompt的positive和negative的quality tag。加在prompt前面還是後面，在Ayaori Control Center中選擇 |
| LoRA | 使用model時透過Ayaori LoRA Loader套用的LoRA及其trigger word。其他LoRA用放在Ayaori LoRA Loader之後的LoRA Loader套用，其trigger word在Ayaori之外新增到prompt中。請不要在兩邊放入同一個LoRA，否則會被套用兩次。 |
| memo | 自由的備忘。不用於產生 |

### 關於載入的設定項目

Ayaori Profile Selector只記錄設定值，不載入model。請在各Loader節點（Load Checkpoint、Load Diffusion Model等）中選擇相同的設定值來載入model。但是，無法載入的組合（`diffusion_model`沒有text encoder或VAE等）會在Ayaori Profile Selector執行時停止產生，並在狀態中顯示修正方法。

選擇沒有profile的model時，`load_type`會根據model的內部資訊判定。`checkpoint`型的model通常同捆了VAE和text encoder，而`diffusion_model`型的model需要另外設定VAE和text encoder。沒有profile的model，text encoder和VAE會恢復為預設值（None），因此選擇`diffusion_model`時需要重新設定。

### 關於模型取樣的設定項目

「模型取樣」的設定項目因model而異。Ayaori Profile Selector根據model的結構判定取樣的種類，並將不使用的設定項目設為無法設定。無法設定的設定項目的值仍會儲存，但不會用於產生。

- SD1.5、SDXL系等: `model_sampling_method`、`zsnr`
- Anima、SD3、Z-Image等: `shift`
- Flux、Chroma、Qwen-Image等: `flux_max_shift`、`flux_base_shift`
- `clip_skip`: 用於text encoder只有CLIP的model

無法判定種類的model（nunchaku等）的所有設定項目都可以設定。無法判定模型取樣的設定項目會顯示為紅色，在確認並重新選擇其值或儲存profile之前，Ayaori Profile Selector的執行會停止。各設定項目的初始值為model的預設值。preset不儲存模型取樣的設定項目。

### family、結構和variant的差異

- **family**（`model_family`）：model結構和prompt寫法相同的一組model（例 illustrious、anima）。例如同樣是SDXL的結構，Illustrious和Pony的quality tag和prompt寫法不同，因此分類為不同的family。family由使用者註冊（分類設定的「註冊family」），使用時選擇。Ayaori Prompt Server在以未註冊的family執行產生時會停止，不進行產生。
- **結構**：依model的file（例 SDXL、Anima）的結構進行的分類。由ComfyUI從file判定。在註冊family時設定結構，選擇結構不同的model時會進行對照，並在狀態中顯示結構不同。
- **variant**：結構相同但層數等不同的衍生model（例 Anima的base、2.9B、3.8B）。從file自動判定，使用者無需輸入。載入了未見過的衍生model時會在狀態中顯示，可以為其命名並註冊。

### preset和預設集

在Ayaori Profile Selector中選擇沒有個別profile的model時，會從目前選擇的預設集中，自動載入適用於該model的預設。

- 預設集是依用途彙整的預設。用節點的`preset_set`選擇使用哪個預設集
- 預設名稱是比對model名稱（包括folder）的正規表示式。不區分大小寫。例如名為`anima`的預設，適用於名稱中包含`anima`的所有model
- 從預設集的上方依序比對，套用最先符合的預設
- 在「預設」tab中，可以將目前的值儲存為預設，或載入已儲存的預設
- 新增同一family的model（例如其他版本）時，可以在「設定檔」tab中點擊「從其他profile複製」，複製原model的profile設定值。`ckpt_name`、模型取樣的設定項目和`memo`不會被複製。僅複製不會儲存，請確認值後點擊「儲存」

### 與Ayaori Size Selector的關係

Ayaori Size Selector的`resolution_select`的候選，從同一`ayaori_pipe`上游的Ayaori Profile Selector的解析度值讀取。一條`ayaori_pipe`只能連接一個Ayaori Profile Selector（用switch等切換的形式也會在執行時停止）。在同一workflow中使用兩種model時，請為每個model分別放置Ayaori Profile Selector、Ayaori Control Center和Ayaori Size Selector。要使用與profile不同的圖像尺寸時，請將Ayaori Size Selector的`use_profile_resolution`設為`Local`，並用`local_preset_select`或`width`・`height`設定。
