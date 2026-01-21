"""
文字对比模块
实现再版信息核对和新旧版本对比功能
"""

import re
from typing import List, Dict, Tuple, Optional
from difflib import SequenceMatcher


class ChangelistParser:
    """解析用户输入的修改清单"""
    
    # 支持的格式模式
    PATTERNS = [
        # 格式1: "旧值 -> 新值" 或 "旧值 → 新值"
        (r'(.+?)\s*(?:->|→|=>|==>)\s*(.+)', 'arrow'),
        # 格式2: "字段: 新值" 或 "字段：新值"
        (r'(.+?)\s*[:：]\s*(.+)', 'colon'),
        # 格式3: 纯文本（视为期望值）
        (r'(.+)', 'plain')
    ]
    
    @classmethod
    def parse(cls, text: str) -> List[Dict]:
        """
        解析修改清单文本
        
        Args:
            text: 用户输入的修改清单，每行一条
            
        Returns:
            解析后的修改项列表，每项包含:
            - type: 'change'(修改) 或 'expect'(期望值)
            - old_value: 旧值（仅change类型）
            - new_value: 新值/期望值
            - field: 字段名（如果有）
            - raw: 原始文本
        """
        items = []
        lines = text.strip().split('\n')
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            item = cls._parse_line(line)
            if item:
                items.append(item)
        
        return items
    
    @classmethod
    def _parse_line(cls, line: str) -> Optional[Dict]:
        """解析单行"""
        # 尝试箭头格式
        arrow_match = re.match(r'(.+?)\s*(?:->|→|=>|==>)\s*(.+)', line)
        if arrow_match:
            return {
                'type': 'change',
                'old_value': arrow_match.group(1).strip(),
                'new_value': arrow_match.group(2).strip(),
                'field': None,
                'raw': line
            }
        
        # 尝试冒号格式
        colon_match = re.match(r'(.+?)\s*[:：]\s*(.+)', line)
        if colon_match:
            field = colon_match.group(1).strip()
            value = colon_match.group(2).strip()
            return {
                'type': 'expect',
                'old_value': None,
                'new_value': value,
                'field': field,
                'raw': line
            }
        
        # 纯文本格式
        return {
            'type': 'expect',
            'old_value': None,
            'new_value': line,
            'field': None,
            'raw': line
        }


class Comparator:
    """文字对比器"""
    
    def __init__(self):
        self.parser = ChangelistParser()
    
    def verify_changes(self, ocr_results: List[Dict], changelist: str) -> Dict:
        """
        验证修改是否正确完成
        
        Args:
            ocr_results: OCR识别结果
            changelist: 修改清单文本
            
        Returns:
            验证结果，包含:
            - success: 是否全部通过
            - items: 每项的验证结果
            - found_items: 找到的OCR项（用于标注）
            - missing_items: 未找到的项
        """
        items = self.parser.parse(changelist)
        results = {
            'success': True,
            'items': [],
            'found_items': [],
            'missing_items': []
        }
        
        # 构建OCR文本索引
        all_text = ' '.join(item['text'] for item in ocr_results)
        
        for item in items:
            check_result = self._verify_single_item(item, ocr_results, all_text)
            results['items'].append(check_result)
            
            if check_result['found']:
                results['found_items'].append(check_result)
            else:
                results['missing_items'].append(check_result)
                results['success'] = False
        
        return results
    
    def _verify_single_item(self, item: Dict, ocr_results: List[Dict], all_text: str) -> Dict:
        """验证单个修改项"""
        new_value = item['new_value']
        old_value = item.get('old_value')
        
        result = {
            'item': item,
            'found': False,
            'matched_ocr': None,
            'message': ''
        }
        
        # 查找新值是否存在
        for ocr_item in ocr_results:
            ocr_text = ocr_item['text']
            
            # 精确匹配
            if new_value == ocr_text:
                result['found'] = True
                result['matched_ocr'] = ocr_item
                result['match_type'] = 'exact'
                result['message'] = f'✓ 找到完全匹配: "{new_value}"'
                break
            
            # 包含匹配
            if new_value in ocr_text:
                result['found'] = True
                result['matched_ocr'] = ocr_item
                result['match_type'] = 'contains'
                result['message'] = f'✓ 找到包含匹配: "{new_value}" 在 "{ocr_text}" 中'
                break
        
        # 如果没找到精确匹配，尝试在全文中查找
        if not result['found'] and new_value in all_text:
            result['found'] = True
            result['match_type'] = 'text_found'
            result['message'] = f'✓ 在全文中找到: "{new_value}"'
        
        # 检查旧值是否还存在（不应该存在）
        if result['found'] and old_value:
            for ocr_item in ocr_results:
                if old_value == ocr_item['text'] or old_value in ocr_item['text']:
                    result['warning'] = f'⚠ 旧值 "{old_value}" 仍然存在'
                    break
        
        if not result['found']:
            result['message'] = f'✗ 未找到: "{new_value}"'
        
        return result
    
    def compare_versions(self, old_results: List[Dict], new_results: List[Dict]) -> Dict:
        """
        对比新旧两个版本的文字差异
        
        Args:
            old_results: 旧版OCR结果
            new_results: 新版OCR结果
            
        Returns:
            对比结果，包含:
            - differences: 差异列表
            - added: 新增的文字
            - removed: 删除的文字
            - changed: 修改的文字
            - unchanged: 未变的文字
        """
        results = {
            'differences': [],
            'added': [],
            'removed': [],
            'changed': [],
            'unchanged': []
        }
        
        # 按位置匹配文字块
        matched_old = set()
        matched_new = set()
        
        # 首先尝试位置匹配
        for i, new_item in enumerate(new_results):
            best_match = None
            best_score = 0
            best_idx = -1
            
            for j, old_item in enumerate(old_results):
                if j in matched_old:
                    continue
                
                # 计算位置相似度
                pos_score = self._position_similarity(old_item, new_item)
                # 计算文字相似度
                text_score = SequenceMatcher(None, old_item['text'], new_item['text']).ratio()
                
                # 综合得分
                score = pos_score * 0.4 + text_score * 0.6
                
                if score > best_score and score > 0.3:
                    best_score = score
                    best_match = old_item
                    best_idx = j
            
            if best_match:
                matched_old.add(best_idx)
                matched_new.add(i)
                
                if best_match['text'] != new_item['text']:
                    # 文字有变化
                    diff = {
                        'type': 'changed',
                        'old_text': best_match['text'],
                        'new_text': new_item['text'],
                        'old_item': best_match,
                        'new_item': new_item
                    }
                    results['differences'].append(diff)
                    results['changed'].append(diff)
                else:
                    # 文字相同
                    results['unchanged'].append({
                        'text': new_item['text'],
                        'item': new_item
                    })
            else:
                # 新版独有（新增）
                diff = {
                    'type': 'added',
                    'text': new_item['text'],
                    'item': new_item
                }
                results['differences'].append(diff)
                results['added'].append(diff)
        
        # 检查旧版独有（删除）
        for j, old_item in enumerate(old_results):
            if j not in matched_old:
                diff = {
                    'type': 'removed',
                    'text': old_item['text'],
                    'item': old_item
                }
                results['differences'].append(diff)
                results['removed'].append(diff)
        
        return results
    
    def _position_similarity(self, item1: Dict, item2: Dict) -> float:
        """计算两个文字块的位置相似度"""
        # 使用中心点距离
        c1 = item1['center']
        c2 = item2['center']
        
        # 假设图片宽高约为 1000x1500（会被实际尺寸标准化）
        dx = abs(c1[0] - c2[0]) / 1000
        dy = abs(c1[1] - c2[1]) / 1500
        
        distance = (dx ** 2 + dy ** 2) ** 0.5
        
        # 距离越小相似度越高
        return max(0, 1 - distance * 2)


def verify_reprint_changes(ocr_results: List[Dict], changelist: str) -> Dict:
    """便捷函数：验证再版修改"""
    comparator = Comparator()
    return comparator.verify_changes(ocr_results, changelist)


def compare_copyright_pages(old_results: List[Dict], new_results: List[Dict]) -> Dict:
    """便捷函数：对比版权页"""
    comparator = Comparator()
    return comparator.compare_versions(old_results, new_results)

