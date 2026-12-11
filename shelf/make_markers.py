"""Make printable ArUco markers marker_1.png ... marker_3.png (4x4 dictionary)."""
import cv2

dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
for marker_id in (1, 2, 3):
    if hasattr(cv2.aruco, "generateImageMarker"):  # OpenCV 4.7 and later
        img = cv2.aruco.generateImageMarker(dictionary, marker_id, 400)
    else:
        img = cv2.aruco.drawMarker(dictionary, marker_id, 400)
    # A white border around the marker is needed for detection.
    img = cv2.copyMakeBorder(img, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=255)
    cv2.imwrite(f"marker_{marker_id}.png", img)
    print(f"Saved marker_{marker_id}.png")
