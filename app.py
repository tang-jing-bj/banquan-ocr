"""
版权页审校OCR工具 - Flask主程序
"""

from flask import Flask, request, jsonify, render_template, send_file
from flask_cors import CORS
from PIL import Image
import io
import os
import base64
import traceback

from ocr_engine import get_ocr_engine
from comparator import verify_reprint_changes, compare_copyright_pages
from annotator import Annotator

app = Flask(__name__)
CORS(app)

# 配置
UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# 全局OCR引擎（延迟初始化）
_ocr = None

def get_ocr():
    """获取OCR引擎（延迟初始化）"""
    global _ocr
    if _ocr is None:
        _ocr = get_ocr_engine()
    return _ocr


def image_to_base64(img: Image.Image) -> str:
    """将PIL Image转换为base64字符串"""
    buffer = io.BytesIO()
    img.save(buffer, format='PNG')
    buffer.seek(0)
    return base64.b64encode(buffer.read()).decode('utf-8')


@app.route('/')
def index():
    """主页"""
    return render_template('index.html')


@app.route('/api/verify', methods=['POST'])
def verify_changes():
    """
    验证再版修改
    
    请求参数:
    - image: 新版版权页图片文件
    - changelist: 修改清单文本
    
    返回:
    - success: 是否全部通过
    - items: 每项验证结果
    - annotated_image: base64编码的标注图片
    """
    try:
        # 获取上传的图片
        if 'image' not in request.files:
            return jsonify({'error': '请上传图片'}), 400
        
        image_file = request.files['image']
        if image_file.filename == '':
            return jsonify({'error': '请选择图片文件'}), 400
        
        # 获取修改清单
        changelist = request.form.get('changelist', '')
        if not changelist.strip():
            return jsonify({'error': '请输入修改清单'}), 400
        
        # 读取图片
        image_bytes = image_file.read()
        img = Image.open(io.BytesIO(image_bytes))
        
        # OCR识别
        ocr = get_ocr()
        ocr_results = ocr.recognize(img)
        
        # 验证修改
        verify_results = verify_reprint_changes(ocr_results, changelist)
        
        # 生成标注图片
        annotator = Annotator()
        annotated_img = annotator.annotate_verification(img, verify_results)
        
        # 转换为base64
        annotated_base64 = image_to_base64(annotated_img)
        
        # 构建响应
        response = {
            'success': verify_results['success'],
            'total_items': len(verify_results['items']),
            'found_count': len(verify_results['found_items']),
            'missing_count': len(verify_results['missing_items']),
            'items': [
                {
                    'raw': item['item']['raw'],
                    'new_value': item['item']['new_value'],
                    'found': item['found'],
                    'message': item['message'],
                    'warning': item.get('warning', '')
                }
                for item in verify_results['items']
            ],
            'annotated_image': f'data:image/png;base64,{annotated_base64}'
        }
        
        return jsonify(response)
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': f'处理失败: {str(e)}'}), 500


@app.route('/api/compare', methods=['POST'])
def compare_versions():
    """
    对比新旧版本
    
    请求参数:
    - old_image: 旧版版权页图片文件
    - new_image: 新版版权页图片文件
    
    返回:
    - differences: 差异列表
    - annotated_image: base64编码的标注图片
    """
    try:
        # 获取上传的图片
        if 'old_image' not in request.files or 'new_image' not in request.files:
            return jsonify({'error': '请上传旧版和新版图片'}), 400
        
        old_file = request.files['old_image']
        new_file = request.files['new_image']
        
        if old_file.filename == '' or new_file.filename == '':
            return jsonify({'error': '请选择图片文件'}), 400
        
        # 读取图片
        old_img = Image.open(io.BytesIO(old_file.read()))
        new_img = Image.open(io.BytesIO(new_file.read()))
        
        # OCR识别
        ocr = get_ocr()
        old_results = ocr.recognize(old_img)
        new_results = ocr.recognize(new_img)
        
        # 对比
        compare_results = compare_copyright_pages(old_results, new_results)
        
        # 生成标注图片
        annotator = Annotator()
        annotated_img = annotator.annotate_comparison(new_img, compare_results)
        
        # 转换为base64
        annotated_base64 = image_to_base64(annotated_img)
        
        # 构建响应
        response = {
            'total_differences': len(compare_results['differences']),
            'changed_count': len(compare_results['changed']),
            'added_count': len(compare_results['added']),
            'removed_count': len(compare_results['removed']),
            'differences': [
                {
                    'type': diff['type'],
                    'old_text': diff.get('old_text', ''),
                    'new_text': diff.get('new_text', diff.get('text', '')),
                }
                for diff in compare_results['differences']
            ],
            'annotated_image': f'data:image/png;base64,{annotated_base64}'
        }
        
        return jsonify(response)
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': f'处理失败: {str(e)}'}), 500


@app.route('/api/ocr', methods=['POST'])
def ocr_only():
    """
    仅执行OCR识别（调试用）
    
    请求参数:
    - image: 图片文件
    
    返回:
    - text: 识别的全部文字
    - items: 详细识别结果
    """
    try:
        if 'image' not in request.files:
            return jsonify({'error': '请上传图片'}), 400
        
        image_file = request.files['image']
        if image_file.filename == '':
            return jsonify({'error': '请选择图片文件'}), 400
        
        # 读取图片
        image_bytes = image_file.read()
        img = Image.open(io.BytesIO(image_bytes))
        
        # OCR识别
        ocr = get_ocr()
        results = ocr.recognize(img)
        full_text = ocr.get_full_text(img)
        
        return jsonify({
            'text': full_text,
            'items': [
                {
                    'text': item['text'],
                    'confidence': item['confidence'],
                    'position': item['rect']
                }
                for item in results
            ]
        })
    
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': f'处理失败: {str(e)}'}), 500


if __name__ == '__main__':
    print("=" * 50)
    print("版权页审校OCR工具")
    print("=" * 50)
    print("启动中，首次运行需要下载OCR模型...")
    print("访问地址: http://localhost:5001")
    print("=" * 50)
    app.run(debug=True, host='0.0.0.0', port=5001)

