from PIL import Image, ImageDraw, ImageFont, ImageFilter

def create_icon():
    # Design: Rounded Blue Square with Play Button and Red Record Dot
    size = (256, 256)
    bg_color = (0, 120, 215) # Windows Blue
    play_color = (255, 255, 255)
    rec_color = (220, 50, 50)
    
    # 1. Base Image (Transparent)
    img = Image.new('RGBA', size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # 2. Rounded Square Background
    padding = 20
    bbox = [padding, padding, size[0]-padding, size[1]-padding]
    draw.rounded_rectangle(bbox, radius=40, fill=bg_color)
    
    # 3. Play Triangle (Centered)
    # Triangle points: (x1, y1), (x2, y2), (x3, y3)
    center_x, center_y = size[0] // 2, size[1] // 2
    triangle_size = 80
    
    # Offset slightly explicitly for visual centering of triangle
    offset_x = 10 
    
    p1 = (center_x - triangle_size//2 + offset_x, center_y - triangle_size)
    p2 = (center_x - triangle_size//2 + offset_x, center_y + triangle_size)
    p3 = (center_x + triangle_size + offset_x, center_y)
    
    draw.polygon([p1, p2, p3], fill=play_color)
    
    # 4. Record Dot (Top Right Corner)
    dot_radius = 25
    dot_center_x = size[0] - padding - 40
    dot_center_y = padding + 40
    
    dot_bbox = [dot_center_x - dot_radius, dot_center_y - dot_radius, 
                dot_center_x + dot_radius, dot_center_y + dot_radius]
    
    draw.ellipse(dot_bbox, fill=rec_color, outline=(255, 255, 255), width=3)

    # Save as ICO
    img.save('macro_icon.ico', format='ICO', sizes=[(256, 256)])
    print("Icon created: macro_icon.ico")

if __name__ == "__main__":
    create_icon()
