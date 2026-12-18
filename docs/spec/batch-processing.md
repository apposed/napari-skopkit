# Spec — batch processing: storage, batcher, view

**Status:** proposed 2026-12-18. Nothing built.

Apply an op, or a chain of ops, to a folder of images, then look at and
compare the results. The loop is trivial; showing the results and comparing
ops is the work, and it belongs to the platform: napari, Fiji, a notebook.

## Three parts

| Part | Does | First version |
|---|---|---|
| **a) Storage** | Saves and loads results, by image and op | Files, laid out like napari-ai-lab |
| **b) Batcher** | Loops over images, runs the op, hands results to storage | `for file in files` |
| **c) View** | Shows an image and its results, per op | napari layers; Fiji its own |

- The batcher knows nothing about how results are stored. It calls `save`.
- The view reads only from storage, never from the batcher. Results from a
  napari run, a Fiji run or a script look the same.

## a) Storage

- `save(result, image, op)`, `load(image, op)`, `images()`, `ops()`.
- First version, a folder:
  - `results/<op>/<image>.tif`
  - Close to napari-ai-lab's `predictions/<segmenter>/<image>.tif`, renamed
    `results`: not every op predicts.
- Other versions later, same interface: everything in one zarr, icechunk, or a
  layout someone else wants.

## b) Batcher

- In: a list of images, an op or a chain of ops with their parameters, a storage.
- Per image: read, run, `save`. Progress after each: "image 3/40".
- The axis plan is made on the first image and reused.
- An image the plan does not fit is skipped, with the reason logged.
- Runs off the GUI thread, as single ops do ([design 0004](../design/0004-running-off-the-gui-thread.md)).

## c) View (napari)

- **Folder input in the Ops panel.** The image input offers "Folder…" next to
  the layers. Same op, form and axis plan: set it up on one open image, then
  point it at a folder. Run writes to storage instead of adding layers.
- **Results browser.** Pick an image from the folder; its results from every
  op come up as one layer each.
  - Comparing ops = toggling those layers, or opening a second viewer.
  - An op not yet run on an image gets an empty layer, so the layer list stays
    the same while scrolling.
- Not a separate Batch panel: it would need its own op picker and form, and
  the two would drift apart.

## What napari-ai-lab already has

| Part | napari-ai-lab |
|---|---|
| Storage | `ImageDataModel`: `predictions/<segmenter>/`, mixed in with image loading |
| Batcher | `SequenceProcessor` (its spec 0006) |
| View | the sequence viewer and one prediction layer per segmenter |

- Its `SliceProcessor` loops over axes an op does not take. Here skop's
  adaptation plan does that (iterate / pass / select), so it is not needed.
- Once storage and the view exist here, napari-ai-lab could depend on
  napari-skopkit for them, as it could for the Environments panel.

## Open

1. Where storage and the batcher live. Shared by napari-skopkit, fiji-skopkit,
   napari-ai-lab and scripts, so not in napari-skopkit alone. Not an op either.
2. Op chains: how one is written down and named in `results/<op>/`.
3. Reading: which reader for a folder of mixed files (bioio/ndevio?).
4. Skip images that already have a result, or always rerun?
5. Does a folder run also open the results browser at the end?
