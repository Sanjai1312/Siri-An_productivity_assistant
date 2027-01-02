# Image analysis and generation for Siri

Proposal only. Siri already reads text from windows and browser pages with Windows OCR and can pass an image to a vision model. The current prompt in `perception.describe` assumes a user interface. Photo analysis needs a separate prompt. Image creation needs a generator that returns pixels.

## 1. Start with attached images

Add an attachment button, drag and drop, and Ctrl+V for clipboard images in `main.py`. Preserve ordinary text paste. Show the preview, an accessible label, a remove button and an explicit choice between an attachment and a screen capture. Support PNG and JPEG first.

Use a new `image_assets.py` to open and verify the image, cap decoded dimensions and file size, correct rotation, and strip metadata from the working copy. Leave the original untouched. Refer to assets by chat-scoped IDs. Pass IDs through the job queue and keep image bytes out of prompts, audit logs and the model's text history.

## 2. Let the Vision specialist answer questions

Register an `analyze_image` tool with `agent.py` and assign it to Vision in `specialists.py`. Keep the existing screen and visual-click tools separate. Reuse OCR for text and the existing `brain.py` image input for visual interpretation. Select a prompt for photos, documents or screenshots. Use a resized copy for the model and the higher-resolution image for OCR. Label uncertain text and distinguish observations from guesses.

For example, attach an error screenshot and ask “What failed?” Then ask “How do I fix it?” The second turn should reuse that image within this chat. Text inside an image cannot authorize an action. When a user refers to an ambiguous image, ask which one.

## 3. Add a generation specialist

Give `generate_image` a separate provider adapter. The supervisor sends the user's prompt, requested size and style to the generator. Keep the generation provider separate from the text-model fallback chain. Before any hosted request, show the provider, data being sent and possible charges. Make uploads of reference images opt-in. Avoid automatic paid retries after ambiguous timeouts.

The reviewer checks that the returned file decodes and matches its declared dimensions. Show a preview with Save as, Regenerate and Delete. Only save to the user's chosen folder on request. Never overwrite an original during editing. Add reference-image editing after basic generation works.

## 4. Fit the laptop and check results

The development laptop has 24 GB of RAM and a GTX 1650 Ti with 4 GB of dedicated GPU memory. Start with the installed local vision model and optional hosted generation. For offline generation, benchmark a lightweight local backend separately at 512 × 512, one image at a time. Release local model resources before switching workloads. Measure peak RAM, GPU memory, generation time, cancellation latency and time to resume chat. Do not enable automatic local generation until the measurements are acceptable.

Keep attachments temporary by default. If the user enables saved attachments, use protected local storage and delete associated copies with the chat. Test malformed images, rotated photos, small text, prompt injection in screenshots, chat isolation, denied uploads, offline operation, invalid provider responses, cancellation and cleanup. Confirm that the original image never changes and typed commands still work.
