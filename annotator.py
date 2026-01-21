"""
图片标注模块
在图片上绘制差异标注框和文字标签
"""

from PIL import Image, ImageDraw, ImageFont
from typing import List, Dict, Tuple, Optional
import io
import os


class Annotator:
    """图片标注器"""
    
    # 颜色定义 (R, G, B, A)
    COLORS = {
        'found': (46, 204, 113, 200),      # 绿色 - 找到/匹配
        'missing': (231, 76, 60, 200),     # 红色 - 未找到/删除
        'changed': (241, 196, 15, 200),    # 黄色 - 修改
        'added': (46, 204, 113, 200),      # 绿色 - 新增
        'warning': (230, 126, 34, 200),    # 橙色 - 警告
        'info': (52, 152, 219, 200)        # 蓝色 - 信息
    }
    
    # 边框颜色（不透明）
    BORDER_COLORS = {
        'found': (46, 204, 113),
        'missing': (231, 76, 60),
        'changed': (241, 196, 15),
        'added': (46, 204, 113),
        'warning': (230, 126, 34),
        'info': (52, 152, 219)
    }
    
    def __init__(self):
        self.font = None
        self._load_font()
    
    def _load_font(self):
        """加载中文字体"""
        # 常见中文字体路径
        font_paths = [
            '/System/Library/Fonts/PingFang.ttc',  # macOS
            '/System/Library/Fonts/STHeiti Light.ttc',
            '/Library/Fonts/Arial Unicode.ttf',
            'C:/Windows/Fonts/msyh.ttc',  # Windows
            'C:/Windows/Fonts/simhei.ttf',
            '/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf',  # Linux
            '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
        ]
        
        for path in font_paths:
            if os.path.exists(path):
                try:
                    self.font = ImageFont.truetype(path, 16)
                    self.font_large = ImageFont.truetype(path, 20)
                    return
                except Exception:
                    continue
        
        # 使用默认字体
        self.font = ImageFont.load_default()
        self.font_large = self.font
    
    def annotate_verification(self, image_input, verify_results: Dict) -> Image.Image:
        """
        标注验证结果
        
        Args:
            image_input: 原始图片
            verify_results: verify_changes的返回结果
            
        Returns:
            标注后的PIL Image对象
        """
        # 加载图片
        if isinstance(image_input, str):
            img = Image.open(image_input)
        elif isinstance(image_input, bytes):
            img = Image.open(io.BytesIO(image_input))
        else:
            img = image_input.copy() if isinstance(image_input, Image.Image) else Image.fromarray(image_input)
        
        # 转换为RGBA以支持透明度
        img = img.convert('RGBA')
        
        # 创建透明图层
        overlay = Image.new('RGBA', img.size, (255, 255, 255, 0))
        draw = ImageDraw.Draw(overlay)
        
        # 绘制找到的项目（绿框）
        for item in verify_results.get('found_items', []):
            ocr_item = item.get('matched_ocr')
            if ocr_item and 'rect' in ocr_item:
                self._draw_box(draw, ocr_item['rect'], 'found', item.get('item', {}).get('new_value', ''))
        
        # 绘制未找到的项目（在图片顶部显示警告）
        y_offset = 10
        for item in verify_results.get('missing_items', []):
            text = f"✗ 未找到: {item.get('item', {}).get('new_value', '')}"
            self._draw_text_badge(draw, (10, y_offset), text, 'missing')
            y_offset += 30
        
        # 合并图层
        img = Image.alpha_composite(img, overlay)
        
        return img.convert('RGB')
    
    def annotate_comparison(self, new_image_input, compare_results: Dict) -> Image.Image:
        """
        标注对比结果
        
        Args:
            new_image_input: 新版图片
            compare_results: compare_versions的返回结果
            
        Returns:
            标注后的PIL Image对象
        """
        # 加载图片
        if isinstance(new_image_input, str):
            img = Image.open(new_image_input)
        elif isinstance(new_image_input, bytes):
            img = Image.open(io.BytesIO(new_image_input))
        else:
            img = new_image_input.copy() if isinstance(new_image_input, Image.Image) else Image.fromarray(new_image_input)
        
        img = img.convert('RGBA')
        overlay = Image.new('RGBA', img.size, (255, 255, 255, 0))
        draw = ImageDraw.Draw(overlay)
        
        # 绘制修改的项目（黄框）
        for diff in compare_results.get('changed', []):
            item = diff.get('new_item')
            if item and 'rect' in item:
                label = f"{diff.get('old_text', '')} → {diff.get('new_text', '')}"
                self._draw_box(draw, item['rect'], 'changed', label)
        
        # 绘制新增的项目（绿框）
        for diff in compare_results.get('added', []):
            item = diff.get('item')
            if item and 'rect' in item:
                self._draw_box(draw, item['rect'], 'added', f"新增: {diff.get('text', '')}")
        
        # 在顶部显示删除的项目
        y_offset = 10
        for diff in compare_results.get('removed', []):
            text = f"已删除: {diff.get('text', '')}"
            self._draw_text_badge(draw, (10, y_offset), text, 'missing')
            y_offset += 30
        
        img = Image.alpha_composite(img, overlay)
        return img.convert('RGB')
    
    def _draw_box(self, draw: ImageDraw.Draw, rect: Dict, color_key: str, label: str = ''):
        """绘制标注框"""
        left = rect['left']
        top = rect['top']
        right = rect['right']
        bottom = rect['bottom']
        
        # 扩展边界
        padding = 3
        left -= padding
        top -= padding
        right += padding
        bottom += padding
        
        # 绘制半透明填充
        fill_color = self.COLORS.get(color_key, self.COLORS['info'])
        fill_with_alpha = (*fill_color[:3], 50)  # 较淡的填充
        draw.rectangle([left, top, right, bottom], fill=fill_with_alpha)
        
        # 绘制边框
        border_color = self.BORDER_COLORS.get(color_key, self.BORDER_COLORS['info'])
        draw.rectangle([left, top, right, bottom], outline=border_color, width=2)
        
        # 绘制标签
        if label:
            # 截断过长的标签
            if len(label) > 30:
                label = label[:27] + '...'
            
            # 计算标签位置（在框上方）
            try:
                bbox = self.font.getbbox(label)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]
            except:
                text_width = len(label) * 10
                text_height = 16
            
            label_x = left
            label_y = top - text_height - 6
            
            if label_y < 0:
                label_y = bottom + 4
            
            # 绘制标签背景
            draw.rectangle(
                [label_x - 2, label_y - 2, label_x + text_width + 4, label_y + text_height + 2],
                fill=(*border_color, 230)
            )
            
            # 绘制标签文字
            draw.text((label_x, label_y), label, fill=(255, 255, 255), font=self.font)
    
    def _draw_text_badge(self, draw: ImageDraw.Draw, position: Tuple[int, int], text: str, color_key: str):
        """绘制文字标签"""
        x, y = position
        
        try:
            bbox = self.font_large.getbbox(text)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
        except:
            text_width = len(text) * 12
            text_height = 20
        
        padding = 6
        border_color = self.BORDER_COLORS.get(color_key, self.BORDER_COLORS['info'])
        
        # 绘制背景
        draw.rectangle(
            [x, y, x + text_width + padding * 2, y + text_height + padding * 2],
            fill=(*border_color, 220)
        )
        
        # 绘制文字
        draw.text((x + padding, y + padding), text, fill=(255, 255, 255), font=self.font_large)


def annotate_verification_result(image_path: str, verify_results: Dict) -> Image.Image:
    """便捷函数：标注验证结果"""
    annotator = Annotator()
    return annotator.annotate_verification(image_path, verify_results)


def annotate_comparison_result(new_image_path: str, compare_results: Dict) -> Image.Image:
    """便捷函数：标注对比结果"""
    annotator = Annotator()
    return annotator.annotate_comparison(new_image_path, compare_results)

