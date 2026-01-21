"""
OCR引擎封装模块
使用PaddleOCR进行中文版权页文字识别
"""

from paddleocr import PaddleOCR
from typing import List, Dict, Tuple, Optional
import numpy as np
from PIL import Image
import io


class OCREngine:
    """OCR识别引擎，封装PaddleOCR"""
    
    _instance: Optional['OCREngine'] = None
    
    def __new__(cls):
        """单例模式，避免重复加载模型"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        # 初始化PaddleOCR，使用中文模型
        # 注意：新版PaddleOCR API已简化，移除了show_log和use_gpu参数
        self.ocr = PaddleOCR(
            use_angle_cls=True,  # 启用方向分类
            lang='ch'            # 中文
        )
        self._initialized = True
    
    def recognize(self, image_input) -> List[Dict]:
        """
        识别图片中的文字
        
        Args:
            image_input: 图片路径(str)、PIL.Image对象、或numpy数组
            
        Returns:
            识别结果列表，每项包含:
            - text: 识别的文字
            - confidence: 置信度
            - bbox: 边界框坐标 [[x1,y1], [x2,y2], [x3,y3], [x4,y4]]
            - center: 中心点坐标 (x, y)
        """
        # 处理不同类型的输入
        if isinstance(image_input, str):
            # 文件路径
            img = image_input
        elif isinstance(image_input, Image.Image):
            # PIL Image转numpy
            img = np.array(image_input)
        elif isinstance(image_input, bytes):
            # 字节流
            img = np.array(Image.open(io.BytesIO(image_input)))
        else:
            img = image_input
        
        # 执行OCR识别
        result = self.ocr.ocr(img, cls=True)
        
        # 解析结果
        parsed_results = []
        if result and result[0]:
            for line in result[0]:
                bbox = line[0]  # 四个角点坐标
                text = line[1][0]  # 识别文字
                confidence = line[1][1]  # 置信度
                
                # 计算中心点
                center_x = sum(p[0] for p in bbox) / 4
                center_y = sum(p[1] for p in bbox) / 4
                
                # 计算边界矩形
                x_coords = [p[0] for p in bbox]
                y_coords = [p[1] for p in bbox]
                rect = {
                    'left': min(x_coords),
                    'top': min(y_coords),
                    'right': max(x_coords),
                    'bottom': max(y_coords)
                }
                
                parsed_results.append({
                    'text': text,
                    'confidence': confidence,
                    'bbox': bbox,
                    'rect': rect,
                    'center': (center_x, center_y)
                })
        
        return parsed_results
    
    def get_full_text(self, image_input) -> str:
        """
        获取图片中的全部文字（合并为单个字符串）
        
        Args:
            image_input: 图片输入
            
        Returns:
            合并后的全部文字
        """
        results = self.recognize(image_input)
        # 按从上到下、从左到右排序
        sorted_results = sorted(results, key=lambda x: (x['center'][1], x['center'][0]))
        return '\n'.join(item['text'] for item in sorted_results)
    
    def find_text(self, image_input, search_text: str, fuzzy: bool = False) -> List[Dict]:
        """
        在图片中查找特定文字
        
        Args:
            image_input: 图片输入
            search_text: 要查找的文字
            fuzzy: 是否模糊匹配
            
        Returns:
            匹配的结果列表
        """
        results = self.recognize(image_input)
        matches = []
        
        for item in results:
            if fuzzy:
                # 模糊匹配：包含关系
                if search_text in item['text'] or item['text'] in search_text:
                    matches.append(item)
            else:
                # 精确匹配
                if search_text == item['text']:
                    matches.append(item)
        
        return matches
    
    def group_by_lines(self, results: List[Dict], threshold: float = 20) -> List[List[Dict]]:
        """
        将识别结果按行分组
        
        Args:
            results: OCR识别结果
            threshold: Y坐标差异阈值，小于此值视为同一行
            
        Returns:
            按行分组的结果
        """
        if not results:
            return []
        
        # 按Y坐标排序
        sorted_results = sorted(results, key=lambda x: x['center'][1])
        
        lines = []
        current_line = [sorted_results[0]]
        current_y = sorted_results[0]['center'][1]
        
        for item in sorted_results[1:]:
            if abs(item['center'][1] - current_y) <= threshold:
                # 同一行
                current_line.append(item)
            else:
                # 新的一行
                # 当前行按X坐标排序
                current_line.sort(key=lambda x: x['center'][0])
                lines.append(current_line)
                current_line = [item]
                current_y = item['center'][1]
        
        # 最后一行
        current_line.sort(key=lambda x: x['center'][0])
        lines.append(current_line)
        
        return lines


# 全局单例
_ocr_engine = None

def get_ocr_engine() -> OCREngine:
    """获取OCR引擎单例"""
    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = OCREngine()
    return _ocr_engine

