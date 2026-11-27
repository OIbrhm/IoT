""" Extract pose from video in data folder """

import argparse
from pathlib import Path

import cv2
import mediapipe as mp
import pandas as pd
from mediapipe.tasks import python as mp_p
from mediapipe.tasks.python import vision


# The joints we care about (RIGHT SIDE ARM)
JOINTS = {"shoulder": 12, "elbow": 14, "wrist": 16, "hip": 24}
NAN = float("NaN")

# Make the the Landmarker (detector) on te joints
def make_landmarker(model_path: Path):
    options = vision.PoseLandmarkerOptions(
        base_options = mp_p.BaseOptions(model_asset_path = str(model_path)),
        running_mode = vision.RunningMode.VIDEO,
        num_poses = 1
    )

    return vision.PoseLandmarker.create_from_options(options)

# Extract those landmarks from the video
def extract(video_path: Path, model_path: Path) -> pd.DataFrame: 
    cap = cv2.VideoCapture(str(video_path))

    # Raise ERROR if there is no video in PATH 
    if not cap.isOpened():
        raise FileNotFoundError(video_path)

    rows = []
    last_ts = -1

    with make_landmarker(model_path) as landmarker:
        while True:
            ok, frame_bgr = cap.read()

            # BREAK at the end of the video / if it cannot be read
            if not ok:
                break

            # Get the real time and shape of the frame
            t_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
            h, w = frame_bgr.shape[:2]

            # Convert the Frame to RGB
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format = mp.ImageFormat.SRGB, data = frame_rgb)

            # Convert timestamps and call detect_for_video
            ts = max(int(round(t_ms)), last_ts + 1)
            last_ts = ts
            result = landmarker.detect_for_video(image, ts)

            found = len(result.pose_landmarks) > 0
            row = {"frame": len(rows), 
                   "t_s": t_ms / 1000, 
                   "detected": found,
                   "width_px": w, 
                   "height_px": h}

            # For the joints we care about update the rows with frame and pose information
            for name, idx in JOINTS.items():
                if found:
                    lm = result.pose_landmarks[0][idx]
                    wl = result.pose_world_landmarks[0][idx]

                    row.update({f"{name}_x": lm.x, 
                                f"{name}_y": lm.y,
                                f"{name}_vis": lm.visibility,
                                f"{name}_wx": wl.x, 
                                f"{name}_wy": wl.y, 
                                f"{name}_wz": wl.z})

                else:
                    row.update({f"{name}_{k}": NAN for k in ("x", "y", "vis", "wx", "wy", "wz")})


            rows.append(row)

            # Every 300 frames print an update
            if len(rows) % 300 == 0:
                print(f"{len(rows)} frames...")

    # Release the Video
    cap.release()

    # Create a table from the frames
    df = pd.DataFrame(rows)
    df["t_s"] -= df["t_s"].iloc[0]

    # Return that table with Frame information
    return df

# What is this for exaclty, I don't really understand the entire block
# What is argparse, etc... - Why not just print?
def main():
    p = argparse.ArgumentParser(description=__doc__) # What is this line?
    p.add_argument("video", type = Path)
    p.add_argument("--session", required = True)
    p.add_argument("--model", type = Path, default = Path("data/media/pose_landmarker_full.task"))
    args = p.parse_args()

    out_dir = Path("data/processed") / args.session
    out_dir.mkdir(parents = True, exist_ok = True)

    df = extract(args.video, args.model)
    df.to_parquet(out_dir / "pose.parquet", index = False)

    print(f"{len(df)} frames, {df['detected'].mean():.1%} detected")
    
    for name in JOINTS:
        print(f"  {name:8s} mean visibility {df[f'{name}_vis'].mean():.2f}")
    
    print(f"saved {out_dir / 'pose.parquet'}")


# 
if __name__ == "__main__":
    main()