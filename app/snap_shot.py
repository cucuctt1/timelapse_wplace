import requests as req
import PIL
from PIL import Image
import numpy as np
from io import BytesIO

#hardcoded url
URL = "https://backend.wplace.live/files/s0/tiles/{}/{}.png"


def retry_handler(func, max_retries=3):
    def wrapper(*args, **kwargs):
        attempts = 0
        while attempts < max_retries:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                attempts += 1
                if attempts == max_retries:
                    raise e
    return wrapper

@retry_handler
def get_tile(tile_X,tile_Y):
    formated_url = URL.format(tile_X,tile_Y)
    res = req.get(formated_url)
    return res.content

def merge_chunks(chunks, rows, cols, chunk_h, chunk_w):
    decoded = []
    for c in chunks:
        if isinstance(c, BytesIO):
            img = Image.open(c).convert("RGBA")  
        elif isinstance(c, Image.Image):
            img = c.convert("RGBA") 
        else:
            raise TypeError(f"Unsupported chunk type: {type(c)}")
        decoded.append(np.array(img))

    full_img = np.zeros((rows * chunk_h, cols * chunk_w, 4), dtype=np.uint8)

    for idx, chunk in enumerate(decoded):
        r = idx // cols
        c = idx % cols
        full_img[r*chunk_h:(r+1)*chunk_h, c*chunk_w:(c+1)*chunk_w, :] = chunk

    return full_img #byte level image

def crop_image(image, x1, y1, x2, y2):
    #error handling
    if x1 < 0 or y1 < 0 or x2 > image.shape[1] or y2 > image.shape[0]:
        raise ValueError("Crop coordinates are out of image bounds.")
    return image[y1:y2, x1:x2, :]


def get_snapshot(cord1,cord2):
    TILE_SIZE = 1000

    #get tile pos

    TstartX = cord1[0]
    TstartY = cord1[1]

    TendX = cord2[0]
    TendY = cord2[1]

    numx = TendX - TstartX + 1
    numy = TendY - TstartY + 1

    #get tiles image
    data_array = []
    for y in range(TstartY,TendY+1):
        for x in range(TstartX,TendX+1):
            tile_data = get_tile(x,y)
            data_array.append(BytesIO(tile_data))


    final_image = merge_chunks(data_array, numy, numx, TILE_SIZE, TILE_SIZE)

    crop_x1 = cord1[2]
    crop_y1 = cord1[3]
    crop_x2 = (numx * TILE_SIZE) - (1000 - cord2[2])
    crop_y2 = (numy * TILE_SIZE) - (1000 - cord2[3])

    cropped_image = crop_image(final_image, crop_x1, crop_y1, crop_x2, crop_y2)
    
    # Replace transparent pixels with placeholder color [158, 189, 255, 255]
    if len(cropped_image.shape) == 3 and cropped_image.shape[2] == 4:  # RGBA
        transparent_mask = cropped_image[:, :, 3] == 0
        cropped_image[transparent_mask] = [158, 189, 255, 255]
    
    #change data type to uint8
    cropped_image = cropped_image.astype(np.uint8)
    return cropped_image

#testing
if __name__ == "__main__":
    cord1 = (1983, 1387, 792, 878)
    cord2 = (1984, 1388,  91, 177)
    snapshot = get_snapshot(cord1,cord2)
    #print bytesize of snapshot to mb
    print(snapshot.nbytes / (1024 * 1024), "MB")
    img = Image.fromarray(snapshot, mode="RGBA")
    #print img size in mb