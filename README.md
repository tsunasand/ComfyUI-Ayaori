<!-- markdownlint-disable -->

<p align="center">
<img src="./images/title.png" width="100%" alt="Ayaori">
</p>

<p align="center">English | <a href="README.ja.md">日本語</a></p>

# ComfyUI-Ayaori

Ayaori is a collection of ComfyUI custom nodes. Its main node saves settings for each model (including the model, TextEncoder, VAE, sampling, model sampling, image size, quality tags, LoRA, etc.) to individual profiles located in the same folder as the model. When a model is selected, it loads the profile with the same name and passes those settings to each node connected to it with wires. It also includes a prompt-saving node that can store prompts and their thumbnails, as well as a node that allows you to replace only a portion of a saved prompt. The collection offers several other useful features as well.

> [!CAUTION]
> These custom nodes were created using generative AI (Claude Code and Codex).  
> Although the specifications were designed by humans and the code was thoroughly reviewed during implementation, please use it only if you understand and accept the above.

## Features

<p align="center">
<img src="./images/Nodes_image.png" width="100%" alt="Nodes image">
</p>

- **Profiles by Model**: When you select a model, loads the profile (`<model name>_ayaprofile.json`) stored in the same folder as the model. For models without a profile, loads the first preset from the selected preset collection that matches the model name.
- **Prompt Management**: Save prompts with folders and thumbnails, then select and load them from the list in the window. You can also randomly select a prompt from your saved prompts.
- **Section Syntax**: Enclose the entire prompt between `[section]:` and `[/]`, and within that, divide the prompt into sections using `[background]:` and `[/]`. Please select section names from the list in the Ayaori Prompt Server Help. For tools like `detailer`, you can pass only the necessary sections using the Ayaori Prompt Extractor.
- **Simultaneous Transmission of Settings and Prompts**: Ayaori Control Center outputs settings to `ayaori_pipe` and prompts to `prompt_pipe`. By connecting a Receiver node to each pipe, you can retrieve these values at your preferred location.
- **Adding LoRA to a Profile**: By specifying the LoRA and trigger words you always use with a particular model in the profile, you can prevent it from being used with the wrong model or forgetting the input. Using the Ayaori LoRA Loader, you can apply the LoRA specified in the profile and on the Ayaori Prompt Server, and you can enable or disable the profile’s trigger words in the Ayaori Control Center.
- **Saving Images**: Are you struggling to figure out the syntax for the Save Image node in ComfyUI? Ayaori Image Saver lets you intuitively format file names using simple syntax that incorporates the date, model name, seed, and more. With a single toggle, you can choose whether to embed all PNG metadata—including ComfyUI workflows, prompts, and A1111-formatted `parameters`—into the image or omit it entirely.

## System Requirements

> [!WARNING]
> We guarantee compatibility only with the **canvas** view; while it may work with the **Vue** view (Nodes 2.0), we cannot guarantee its functionality.  
> Multi-user functionality is not supported; please use this in single-user mode.

- This has been tested and confirmed to work with ComfyUI 0.48.0.
- No additional Python packages are required. When using gguf models, you'll need a separate custom node that supports gguf.
- When ComfyUI is running with the `--multi-user` option, you cannot edit profiles or presets, nor can you randomly select prompts using the Ayaori Prompt Server.

## Installation

Install with ComfyUI Manager **(recommended)**.  
Open the Custom Nodes Manager from ComfyUI Manager and enter **ayaori** in the Search field.  
Find **ComfyUI-Ayaori** in the list of nodes that appears, and click **Install** next to the node name.  

Alternatively, run `git clone` inside the `custom_nodes` folder in ComfyUI (requires Git).  

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/tsunasand/ComfyUI-Ayaori.git
```

Please restart ComfyUI after installation.  

## Getting started

A sample workflow is included.  
Please open **Ayaori_workflow_example1** from ComfyUI-Ayaori, which you can find in the list of ComfyUI templates.  
The notes (Markdown notes) within the workflow specify which files need to be re-selected before use, as well as any additional custom nodes that are required.  

Minimal steps for creating a profile yourself:  

1. Place the **Ayaori Profile Selector** and select a model using `ckpt_name`.
2. Open the window using **Open Profile Window**, then select `model_family`.
3. For models that do not include a VAE or text encoder in the file (such as files containing only a diffusion model), please select “text encoder,” `text_encoder_type`, and ‘VAE’ in the **Loading** section.
4. Please click **Save**. From now on, when you select this model, the saved settings will be loaded.

For detailed explanations, please refer to the **Help** in Ayaori Profile Selector, Ayaori Prompt Server, and Ayaori Image Saver. In the Ayaori Profile Selector window, a brief description will appear when you hover your mouse over an item name.  

:beginner: If the display becomes distorted immediately after switching between Canvas and Vue, please press F5 to refresh the page.  
:beginner: Ayaori does not automatically resize nodes. If the content does not fit, please adjust the node size yourself.  


## Nodes

| Category | Nodes | Overview |
|---|---|---|
| Profile | Ayaori Profile Selector | Select a model, edit and save the profile. Pass the profile settings to the corresponding downstream nodes. |
| Profile | Ayaori Control Center | Receives profile settings and prompts, then outputs the settings to `ayaori_pipe` and the prompt—which combines the quality tag and trigger word—to `prompt_pipe`. Lets you turn the trigger words ON and OFF, and displays a connection diagram (Connections) that shows how the Ayaori nodes are connected. |
| Loader | Ayaori Universal Loader | Load the model, text encoder, and VAE according to the profile settings, and apply the model sampling settings. Automatically handles U-NET and DiT models based on the profile; GGUF models are also available. |
| Loader | Ayaori LoRA Loader | Apply the LoRA written in the profile and on the Ayaori Prompt Server. Supports Anima's layer-by-layer remapping. |
| Prompt | Ayaori Prompt Server | Save and load prompts along with their thumbnails. It supports section syntax and random prompt selection. |
| Prompt | Ayaori Prompt Receiver | Extract the positive and negative prompts built by the Ayaori Control Center |
| Prompt | Ayaori Prompt Extractor | Select and extract a section by name (e.g., for use by a detailer) |
| Pipe | Ayaori Settings Receiver | Extract selected items (such as steps, cfg, sampler, etc.) from `ayaori_pipe` |
| Image | Ayaori Size Selector | Select the image size and batch size, then create a latent. You can choose from the image sizes set in the profile (you can also specify or select a different size directly in the node). |
| Image | Ayaori Scale Calc | Calculate the resolution and tile size after scaling |
| Image | Ayaori Image Saver | Save the image. You can specify the format for the filename and choose whether or not to include metadata. |
| Utility | Ayaori Multi Seed | Create three seeds from a single master seed by choosing to either add to it, subtract from it, or leave it as is. |
| Utility | Ayaori Text | A text node that allows for the inclusion of comments (`//`, `/* */`). During output, the comments are removed, as are redundant `,`, `\|`, line breaks, and whitespace. |
| Utility | Ayaori Text Concat | Combine up to three input texts using `,` as a separator, and remove any redundant `,`, `\|`, line breaks, or whitespace. |
| Utility | Ayaori List | Create a list of prompts, where each entry is a segment spanning from `Number:` to `---`. |
| Utility | Ayaori List Extractor | Retrieves a set of prompts from an "Ayaori List"—either by specifying an index number or by selecting one at random. It prepares the output for transmission to the "Ayaori Prompt Server" and allows for the replacement of prompts within the server by specifying a Section |
| Utility | Ayaori Show Anything | Display any value on the screen. Pass the value along downstream as it is. |
| Conditional | Ayaori If Value | Based on a Boolean value, output one of two numbers as an INT, FLOAT, or STRING. |
| Conditional | Ayaori Compare Value | Compare a value with a number (using `==`, `>`, etc.) to produce a Boolean. |
| Routing | Ayaori Lazy Switch 4 / 3x3 / 2x3 | A lazy switch that toggles inputs without executing the unselected input source. |
| Routing | Ayaori Wire Breaker | When inserted into a wire, you can choose between "Stop Downstream" (preventing the execution of subsequent nodes) and "Stop Output Value" (allowing execution to continue, but without passing the value along). Note that for mandatory inputs that lack an associated widget, the original value will still be passed through even when "Stop Output Value" is selected. |

## Storage Location

| Saved Settings | File Location |
|---|---|
| Profile | In the same folder as the model `<Model Name>_ayaprofile.json` |
| Prompt | `ComfyUI/user/<Username>(Usually default)/ComfyUI_Ayaori/prompts/` |
| Presets, Size Presets, etc. | `ComfyUI/user/default/ComfyUI_Ayaori/` (Applies to all users)|

## Backup

Ayaori does not save configuration files anywhere other than the designated storage location.  
By backing up the profiles in your model folders and the whole `ComfyUI_Ayaori` folder, you can restore your environment to its original state.  
Since the size and placement of nodes are saved in the workflow, they are not saved in the configuration file.  
Values configured directly on each node, as well as settings that are not saved in profiles, presets, or similar locations, will not be restored.  

## Help

This content is the same as the Help built into the node.  

- [Ayaori Profile Selector](guides/selector_help.md#english)
- [Ayaori Prompt Server](guides/server_help.md#english)
- [Ayaori Image Saver](guides/saver_help.md#english)

## License

[MIT](LICENSE)
