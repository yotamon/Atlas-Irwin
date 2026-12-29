"""Cut the 3000 px cover into layers: the synth city, the painting, and the hand-drawn letters."""
import cv2
import numpy as np

cover = cv2.imread(str(COVER))  # noqa: F821 (COVER and LAYERS are given by `tv prepare`)
save = lambda name, image: cv2.imwrite(str(LAYERS / name), image)  # noqa: E731, F821

# Outline of the synth city, traced on a 0.68 scale view of the painting.
CITY = [(22,1367),(22,1306),(30,1296),(75,1290),(75,1165),(130,1105),(178,1075),(178,1018),(192,1012),(192,940),(203,940),(203,1010),(250,1008),(250,800),(318,752),(340,739),(340,666),(350,666),(350,738),(390,745),(390,730),(457,692),(457,613),(532,577),(532,520),(550,508),(550,420),(572,408),(572,385),(618,358),(618,318),(627,318),(627,355),(640,365),(640,248),(672,232),(672,40),(684,40),(684,230),(765,280),(765,402),(812,375),(812,248),(848,232),(848,200),(856,200),(856,232),(912,262),(912,425),(948,445),(948,560),(992,575),(992,605),(1018,620),(1018,674),(1080,696),(1080,777),(1086,795),(1093,802),(1135,799),(1135,905),(1157,900),(1157,840),(1166,840),(1166,893),(1205,915),(1210,987),(1240,987),(1240,952),(1275,957),(1275,987),(1318,1002),(1318,1072),(1345,1082),(1347,1155),(1385,1140),(1420,1170),(1420,1305),(1500,1309),(1528,1323),(1538,1337),(1538,1367)]
mask = np.zeros(cover.shape[:2], np.uint8)
cv2.fillPoly(mask, [(np.array(CITY, float) / 0.68 + [400, 500]).astype(np.int32)], 255)
mask = cv2.GaussianBlur(cv2.erode(mask, np.ones((3, 3))), (0, 0), 1.1)
save("city.png", np.dstack([cover, mask])[540:2530, 400:2760])
save("painting.png", cv2.resize(cover[330:2720, 250:2750], (1800, 1800), interpolation=cv2.INTER_AREA))


def letters(box):
    """The separate glyphs in one line of the cover's lettering, left to right."""
    x, y, w, h = box
    grey = cv2.cvtColor(cover[y:y + h, x:x + w], cv2.COLOR_BGR2GRAY)
    n, labels, stats, _ = cv2.connectedComponentsWithStats((grey < 110).astype(np.uint8))
    out = []
    for _, i in sorted((stats[i][0], i) for i in range(1, n) if stats[i][3] > 90):
        X, Y, W, H = stats[i][:4]
        part = np.s_[Y - 3:Y + H + 3, X - 3:X + W + 3]
        alpha = np.clip((175 - grey[part].astype(float)) / 130, 0, 1)
        out.append((alpha * cv2.dilate((labels[part] == i).astype(np.uint8), np.ones((5, 5))) * 255).astype(np.uint8))
    return out


glyphs = {}
for box, line in (((180, 70, 920, 190), "ATLASIRWIN"), ((1700, 2780, 1130, 200), "LOVELIKETHIS")):
    found = letters(box)
    assert len(found) == len(line), f"{line}: found {len(found)} letters"
    for character, glyph in zip(line, found):
        glyphs.setdefault(character, glyph)


def text(line, cap=74, track=0.10):
    out = []
    for character in line:
        if character == " ":
            out.append(np.zeros((cap + 6, int(cap * 0.26)), np.uint8))
            continue
        g = glyphs[character]
        out.append(cv2.resize(g, (max(1, int(g.shape[1] * (cap + 6) / g.shape[0])), cap + 6), interpolation=cv2.INTER_AREA))
        out.append(np.zeros((cap + 6, int(cap * track)), np.uint8))
    return np.hstack(out)


save("artist.png", text("ATLAS IRWIN"))
save("title.png", text("LOVE LIKE THIS"))
