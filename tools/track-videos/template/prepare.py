"""Cut the cover into the layers this video needs. `tv prepare` provides COVER (a file) and LAYERS (a folder)."""
import cv2

cover = cv2.imread(str(COVER))  # noqa: F821
cv2.imwrite(str(LAYERS / "cover.png"), cover)  # noqa: F821
