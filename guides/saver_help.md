## English

### Writing the file name

Write the file name in `filename_format`. Parts separated by `/` become folders under the output folder (missing folders are created).

Example: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_123456_00001.png`

The following words are replaced with values when the image is saved. A word can be written as `date`, `%date` or `%date%`. To write words one after another, separate them with `%` as in `%date%time%`; a `_` is put between the values (`%date%time%` → `2026-11-01_213045`, `%date%50` → `2026-11-01_50`). A word written without `%` is not replaced when it touches letters or digits (`date2` stays as it is).

| Word | Replaced with |
|---|---|
| `date` | The date of saving (e.g. `2026-11-01`) |
| `time` | The time of saving (e.g. `213045`) |
| `model` | The model name (without folder and extension) |
| `seed` | The value connected to `seed_value` |
| `steps` | steps from the profile |
| `cfg` | cfg from the profile |
| `sampler` | sampler from the profile |
| `scheduler` | scheduler from the profile |
| `width`, `height` | The width and height of the saved image |
| `upscale_ratio` | The width of the saved image ÷ the initial generation width (Ayaori Size Selector), up to 2 decimal places. Empty when Ayaori Size Selector is not used |

`steps`, `cfg`, `sampler`, `scheduler` and `upscale_ratio` have values only when `ayaori_pipe` is connected. `width` and `height` have values even when `ayaori_pipe` is not connected. When `ayaori_pipe` is not connected, `model` becomes `unknown`.

### Empty values

A word with no value (such as `seed` when nothing is connected to `seed_value`) is removed together with the separator just before it (`_` or `-`). Separators never pile up like `__`.

Example (no seed): `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_00001.png`

### Sequence number

A sequence number (`_00001`) is always added at the end of the file name. It has 5 digits and gets longer after `99999` (`_100000`). When the file name is empty, only the number is used (`00001`). Numbers continue within the destination folder and do not restart when other parts of the name differ. png, jpeg and webp share the same sequence.

### Names that cannot be saved

A name that points outside the output folder, such as one containing `..` or a path starting with a drive name (e.g. `C:/`), stops without saving.

### metadata_mode

| Value | Written into the image |
|---|---|
| `raw` | ComfyUI's workflow and prompt (loading the image into ComfyUI brings back the workflow), and A1111-style `parameters` (tools that show metadata can display the prompt and settings) |
| `stripped` | Nothing |

With `raw`, the model name, LoRA names and each node's input values (including folder paths) remain in the image. If you do not want them to remain when you give the image to others, use `stripped`.

jpeg and webp never carry metadata, whatever `metadata_mode` is.

### What parameters contains

- Prompt and Negative prompt: the prompt built by Ayaori Control Center
- LoRA: the LoRAs that Ayaori LoRA Loader applied (from the profile, Ayaori Prompt Server including what Ayaori List Extractor sends to it, and the prompt of Ayaori Control Center), written as `<lora:name:model:clip>`
- steps, sampler, scheduler, cfg, seed, image size, model name

`parameters` is not written when `ayaori_pipe` is not connected. Prompt text added or changed after Ayaori Control Center, and LoRAs applied by nodes other than Ayaori LoRA Loader (for example a LoRA loader you add after it), are not included. A `<lora:...>` written in the Negative prompt stays there as text.

If you switch between models with and without LoRAs using a switch node, the LoRAs of the side that was not selected may be included. To turn LoRAs on and off, bypass Ayaori LoRA Loader or set both the model and clip strengths to 0.

### Opening the save folder

Press "📂 Open Folder" to open the folder of the last saved image in the OS file manager (Explorer on Windows). The destination changes with `filename_format` (date and so on), so the folder that opens is the one used by the last save.

When nothing has been saved yet (right after placing the node, or after reloading the page), nothing opens and the status area says so. Run the workflow once first.

## 日本語

### 保存名の書き方

`filename_format`に保存名を書きます。`/`で区切ると、output folderの下のfolderになります（無いfolderは自動で作ります）。

例: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_123456_00001.png`

次の語は、保存の時に値へ置き換わります。語は`date`、`%date`、`%date%`のどれで書いても同じです。語を続けて書く時は、`%date%time%`のように`%`で区切ると、値の間に`_`が入ります（`%date%time%` → `2026-11-01_213045`、`%date%50` → `2026-11-01_50`）。`%`を付けない語は、英字や数字に接していると置き換わりません（`date2`はそのまま）。

| 語 | 置き換わる値 |
|---|---|
| `date` | 保存した日付（例 `2026-11-01`） |
| `time` | 保存した時刻（例 `213045`） |
| `model` | model名（folderと拡張子を除いた名前） |
| `seed` | `seed_value`につないだ値 |
| `steps` | profileのsteps |
| `cfg` | profileのcfg |
| `sampler` | profileのsampler |
| `scheduler` | profileのscheduler |
| `width`、`height` | 保存した画像の幅と高さ |
| `upscale_ratio` | 保存した画像の幅 ÷ 最初に生成した幅（Ayaori Size Selectorの大きさ）。小数2桁まで。Ayaori Size Selectorを通していない時は空 |

`steps`、`cfg`、`sampler`、`scheduler`、`upscale_ratio`は、`ayaori_pipe`をつないだ時だけ値が入ります。`width`、`height`は`ayaori_pipe`をつないでいない時も入ります。`ayaori_pipe`をつないでいない時、`model`は`unknown`になります。

### 値が空の時

値の無い語（`seed_value`をつないでいない時の`seed`等）は、すぐ前の区切り（`_`か`-`）と一緒に消えます。`__`のように区切りが重なることはありません。

例（seedなし）: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_00001.png`

### 通し番号

保存名の末尾には、必ず通し番号（`_00001`）が付きます。番号は5桁で、`99999`を超えると桁が増えます（`_100000`）。名前が空の時は番号だけになります（`00001`）。番号は保存先folderの中で続き番号になり、名前の他の部分が違っても数え直しません。png、jpeg、webpは同じ番号の並びで数えます。

### 保存できない書き方

`..`や、ドライブ名から始まるpath（例 `C:/`）など、output folderの外を指す書き方をすると、保存せずに止まります。

### metadata_mode

| 値 | 画像に書くもの |
|---|---|
| `raw` | ComfyUIのworkflowとprompt（画像をComfyUIに読み込むとworkflowが戻ります）と、A1111形式の`parameters`（metadataを表示するツールでpromptや設定が見えます） |
| `stripped` | 何も書きません |

`raw`では、model名、LoRA名、各ノードの入力値（folderのpath等を含む）が画像に残ります。画像を人に渡す時に残したくない場合は`stripped`にしてください。

jpegとwebpには、`metadata_mode`によらずmetadataを書きません。

### parametersに入るもの

- promptとNegative prompt: Ayaori Control Centerが組み立てたprompt
- LoRA: Ayaori LoRA Loaderが当てたLoRA（profile、Ayaori Prompt Server（Ayaori List Extractorから送った分を含む）、Ayaori Control Centerのpromptの分）を`<lora:名前:model:clip>`の形で
- steps、sampler、scheduler、cfg、seed、画像の大きさ、model名

`ayaori_pipe`をつないでいない時は`parameters`を書きません。Ayaori Control Centerより後で足したり書き換えたりしたpromptと、Ayaori LoRA Loader以外のノード（後ろに足したLoRAのLoader等）で当てたLoRAは入りません。Negative promptに書いた`<lora:…>`は文字のまま入ります。

切替えのノードでLoRAありとLoRAなしのmodelを切り替えると、選ばなかった側のLoRAが入ることがあります。LoRAの入り切りは、Ayaori LoRA Loaderのバイパスか、modelとclipの強さを両方0にして行ってください。

### 保存先のfolderを開く

「📂 Open Folder」を押すと、最後に保存した画像のfolderを、OSのファイルマネージャー（Windowsではエクスプローラー）で開きます。保存先は`filename_format`（日付等）で変わるので、開くのは最後に保存した時のfolderです。

ノードを置いた直後や、ページを読み込み直した後など、まだ保存していない時は何も開かず、status欄にそう出ます。先にworkflowを1回実行してください。

## 简体中文

### 文件名的写法

在`filename_format`中写入文件名。用`/`分隔的部分会成为output文件夹下的文件夹（不存在的文件夹会自动创建）。

示例: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_123456_00001.png`

以下词语在保存时会被替换为对应的值。词语写成`date`、`%date`或`%date%`都一样。连续书写词语时，像`%date%time%`这样用`%`分隔，值之间会加上`_`（`%date%time%` → `2026-11-01_213045`，`%date%50` → `2026-11-01_50`）。不加`%`的词语如果紧挨着字母或数字，则不会被替换（`date2`保持原样）。

| 词语 | 替换为 |
|---|---|
| `date` | 保存的日期（例 `2026-11-01`） |
| `time` | 保存的时间（例 `213045`） |
| `model` | model名称（不含文件夹和扩展名） |
| `seed` | 连接到`seed_value`的值 |
| `steps` | profile的steps |
| `cfg` | profile的cfg |
| `sampler` | profile的sampler |
| `scheduler` | profile的scheduler |
| `width`、`height` | 保存的图像的宽和高 |
| `upscale_ratio` | 保存的图像的宽 ÷ 最初生成的宽（Ayaori Size Selector的尺寸）。最多保留2位小数。未经过Ayaori Size Selector时为空 |

`steps`、`cfg`、`sampler`、`scheduler`、`upscale_ratio`只有在连接了`ayaori_pipe`时才有值。`width`、`height`在未连接`ayaori_pipe`时也有值。未连接`ayaori_pipe`时，`model`为`unknown`。

### 值为空时

没有值的词语（未连接`seed_value`时的`seed`等）会与它前面的分隔符（`_`或`-`）一起删除。不会出现`__`这样分隔符重叠的情况。

示例（无seed）: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_00001.png`

### 序号

文件名末尾总会加上序号（`_00001`）。序号为5位，超过`99999`后位数会增加（`_100000`）。文件名为空时只使用序号（`00001`）。序号在保存目标文件夹内连续递增，名称的其他部分不同也不会重新计数。png、jpeg、webp共用同一序号。

### 无法保存的写法

如果写法指向output文件夹之外，例如包含`..`或以驱动器名开头的路径（例 `C:/`），将不保存并停止。

### metadata_mode

| 值 | 写入图像的内容 |
|---|---|
| `raw` | ComfyUI的workflow和prompt（将图像载入ComfyUI即可恢复workflow），以及A1111格式的`parameters`（显示元数据的工具可以看到prompt和设置） |
| `stripped` | 不写入任何内容 |

使用`raw`时，model名称、LoRA名称、各节点的输入值（包括文件夹路径等）会保留在图像中。如果把图像交给他人时不想保留这些信息，请设为`stripped`。

无论`metadata_mode`如何，jpeg和webp都不写入元数据。

### parameters包含的内容

- prompt和Negative prompt: Ayaori Control Center组合的prompt
- LoRA: Ayaori LoRA Loader应用的LoRA（来自profile、Ayaori Prompt Server（包括从Ayaori List Extractor发送的部分）以及Ayaori Control Center的prompt），以`<lora:名称:model:clip>`的形式
- steps、sampler、scheduler、cfg、seed、图像尺寸、model名称

未连接`ayaori_pipe`时不写入`parameters`。在Ayaori Control Center之后添加或修改的prompt，以及由Ayaori LoRA Loader以外的节点（例如在其后添加的LoRA Loader）应用的LoRA不会包含在内。写在Negative prompt中的`<lora:…>`会作为文字保留。

如果用切换节点在带LoRA和不带LoRA的model之间切换，未选中的分支的LoRA可能会被包含在内。要开启或关闭LoRA，请绕过（bypass）Ayaori LoRA Loader，或将model和clip的强度都设为0。

### 打开保存文件夹

按下“📂 Open Folder”，会用操作系统的文件管理器（Windows上为资源管理器）打开最后保存的图像所在的文件夹。保存位置会随`filename_format`（日期等）变化，因此打开的是最后一次保存时的文件夹。

尚未保存时（刚放置节点后、重新载入页面后等），不会打开任何内容，status栏中会显示提示。请先运行一次workflow。

## 繁體中文

### 檔案名稱的寫法

在`filename_format`中寫入檔案名稱。以`/`分隔的部分會成為output資料夾下的資料夾（不存在的資料夾會自動建立）。

範例: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_123456_00001.png`

以下詞語在儲存時會被替換為對應的值。詞語寫成`date`、`%date`或`%date%`都一樣。連續書寫詞語時，像`%date%time%`這樣用`%`分隔，值之間會加上`_`（`%date%time%` → `2026-11-01_213045`，`%date%50` → `2026-11-01_50`）。不加`%`的詞語如果緊鄰字母或數字，則不會被替換（`date2`保持原樣）。

| 詞語 | 替換為 |
|---|---|
| `date` | 儲存的日期（例 `2026-11-01`） |
| `time` | 儲存的時間（例 `213045`） |
| `model` | model名稱（不含資料夾和副檔名） |
| `seed` | 連接到`seed_value`的值 |
| `steps` | profile的steps |
| `cfg` | profile的cfg |
| `sampler` | profile的sampler |
| `scheduler` | profile的scheduler |
| `width`、`height` | 儲存的圖像的寬和高 |
| `upscale_ratio` | 儲存的圖像的寬 ÷ 最初生成的寬（Ayaori Size Selector的尺寸）。最多保留2位小數。未經過Ayaori Size Selector時為空 |

`steps`、`cfg`、`sampler`、`scheduler`、`upscale_ratio`只有在連接了`ayaori_pipe`時才有值。`width`、`height`在未連接`ayaori_pipe`時也有值。未連接`ayaori_pipe`時，`model`為`unknown`。

### 值為空時

沒有值的詞語（未連接`seed_value`時的`seed`等）會與它前面的分隔符號（`_`或`-`）一起刪除。不會出現`__`這樣分隔符號重疊的情況。

範例（無seed）: `date/date_model_seed` → `2026-11-01/2026-11-01_waiANIMA_v10Base10_00001.png`

### 序號

檔案名稱末尾一定會加上序號（`_00001`）。序號為5位數，超過`99999`後位數會增加（`_100000`）。檔案名稱為空時只使用序號（`00001`）。序號在儲存目標資料夾內連續遞增，名稱的其他部分不同也不會重新計數。png、jpeg、webp共用同一序號。

### 無法儲存的寫法

如果寫法指向output資料夾之外，例如包含`..`或以磁碟機名稱開頭的路徑（例 `C:/`），將不儲存並停止。

### metadata_mode

| 值 | 寫入圖像的內容 |
|---|---|
| `raw` | ComfyUI的workflow和prompt（將圖像載入ComfyUI即可還原workflow），以及A1111格式的`parameters`（顯示中繼資料的工具可以看到prompt和設定） |
| `stripped` | 不寫入任何內容 |

使用`raw`時，model名稱、LoRA名稱、各節點的輸入值（包括資料夾路徑等）會保留在圖像中。如果將圖像交給他人時不想保留這些資訊，請設為`stripped`。

無論`metadata_mode`為何，jpeg和webp都不寫入中繼資料。

### parameters包含的內容

- prompt和Negative prompt: Ayaori Control Center組合的prompt
- LoRA: Ayaori LoRA Loader套用的LoRA（來自profile、Ayaori Prompt Server（包括從Ayaori List Extractor傳送的部分）以及Ayaori Control Center的prompt），以`<lora:名稱:model:clip>`的形式
- steps、sampler、scheduler、cfg、seed、圖像尺寸、model名稱

未連接`ayaori_pipe`時不寫入`parameters`。在Ayaori Control Center之後新增或修改的prompt，以及由Ayaori LoRA Loader以外的節點（例如在其後新增的LoRA Loader）套用的LoRA不會包含在內。寫在Negative prompt中的`<lora:…>`會以文字保留。

如果用切換節點在帶LoRA和不帶LoRA的model之間切換，未選取的分支的LoRA可能會被包含在內。要開啟或關閉LoRA，請略過（bypass）Ayaori LoRA Loader，或將model和clip的強度都設為0。

### 開啟儲存資料夾

按下「📂 Open Folder」，會以作業系統的檔案管理程式（Windows 上為檔案總管）開啟最後儲存的圖像所在的資料夾。儲存位置會隨`filename_format`（日期等）變化，因此開啟的是最後一次儲存時的資料夾。

尚未儲存時（剛放置節點後、重新載入頁面後等），不會開啟任何內容，status欄會顯示提示。請先執行一次workflow。
