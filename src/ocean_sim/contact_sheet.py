"""Contact sheet for the visual pilot review: middle frame per episode, clean and GT overlay."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

from .episode import artifact, frame_path, labels_at, overlay


def frame(video, index, destination):
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(video),'-vf',f'select=eq(n\\,{index})',
                    '-frames:v','1',str(destination)], check=True)
    with Image.open(destination) as image:
        return image.convert('RGB')


def sheet(dataset, output, camera='C-M', width=640):
    dataset = Path(dataset).resolve()
    manifest = json.loads(artifact(dataset, 'manifest.json').read_text(encoding='utf-8'))
    tiles = []
    with TemporaryDirectory() as tmp:
        for entry in manifest['episodes']:
            meta_path = artifact(dataset, entry['metadata'])
            meta = json.loads(meta_path.read_text(encoding='utf-8'))
            middle = meta['config']['frames'] // 2
            row = []
            if meta.get('media_profile') == 'water-frames':
                with Image.open(artifact(meta_path.parent, frame_path(camera, middle))) as image:
                    clean = image.convert('RGB')
                row = [clean, overlay(clean, labels_at(meta_path.parent, meta)[middle], camera)]
            else:
                for kind in ('clean', 'overlay'):
                    video = artifact(meta_path.parent, meta['videos'][camera][kind]['path'])
                    row.append(frame(video, middle, Path(tmp)/f"{entry['episode_id']}-{kind}.png"))
            row = [image.resize((width, round(image.height*width/image.width)), Image.Resampling.LANCZOS) for image in row]
            caption = (f"{entry['episode_id']} | {entry['split']} | {entry['condition']} | "
                       f"Welle {meta['config']['wave']['amplitude']:.2f} m | Licht {meta['config']['light']['energy']:.1f} | "
                       f"Frame {middle} | {camera} | {meta['engine']}")
            tiles.append((row, caption))
    tile_h = max(row[0].height for row, _ in tiles)
    pad = 22
    canvas = Image.new('RGB', (2*width + 6, len(tiles)*(tile_h + pad)), '#101218')
    draw = ImageDraw.Draw(canvas)
    for i, (row, caption) in enumerate(tiles):
        y = i*(tile_h + pad)
        draw.text((6, y + 4), caption, fill='white', font_size=13)
        for j, image in enumerate(row):
            canvas.paste(image, (j*(width + 6), y + pad))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output, quality=90)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dataset', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--camera', default='C-M', choices=('C-L', 'C-M', 'C-R'))
    args = parser.parse_args()
    print(sheet(args.dataset, args.output, args.camera))


if __name__ == '__main__':
    main()
