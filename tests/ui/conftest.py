import os

# No window system needed for tests. Must be set before Qt starts.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
