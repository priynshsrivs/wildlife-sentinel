# Environmental correction head

`environment_head.npz` contains NumPy weights for a six-class logistic classifier
over the mean and standard deviation of frozen YAMNet embeddings. Runtime needs
only NumPy, which the existing audio service already uses. It is loaded only when
the SavedModel SHA256 matches the backbone recorded in `environment_head.json`.

The classifier was fitted to 96 ESC-50 recordings from folds 1 and 2: chainsaw,
engine, hand saw, birds, rain and wind (16 recordings per class). Fold 4 was used
for calibration; folds 3 and 5 were excluded from fitting. Metadata lists every
training and calibration filename. The regularization coefficient was 0.1 and
the application only accepts corrections with class probability >= 0.85.

This is a limited-domain research model, not a general safety classifier. It
cannot veto threshold-qualified gunfire or explosions with confidence >= 0.85.
It cannot turn unrelated recognized speech/music into harmless weather. Weak
tool-event recovery requires support from YAMNet as well as the learned head.
Gunshot/forest-CCTV accuracy is not established by the environmental evaluation.

Source, citations and recording attribution: <https://github.com/karolpiczak/ESC-50>.
ESC-50's non-ESC-10 material is licensed CC BY-NC; respect the dataset's licensing
and individual recording credits. These weights are supplied for the academic
project and are not cleared for commercial deployment. No recordings are bundled.

Reproduce using `training/train_environment_head.py`; it downloads only the
selected labelled recordings and does not modify the YAMNet backbone.
