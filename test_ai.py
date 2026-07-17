import os
from typing import List
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

# شحن مفتاحك السري من ملف الأسرار إلى النظام
load_dotenv()

# تعريف هيكل الإجابة المطلوب باستخدام Pydantic


class HarmfulIngredient(BaseModel):
    name: str
    reason: str


class AnalysisResponse(BaseModel):
    safety_score: int = Field(description="درجة الأمان من 1 إلى 10")
    skin_type_compatibility: bool = Field(
        description="هل يناسب بشرة المستخدمة أم لا")
    harmful_ingredients: List[HarmfulIngredient] = Field(
        description="المواد الضارة المكتشفة مع سبب ضررها")
    medical_verdict: str = Field(
        description="القرار الطبي النهائي باللغة العربية بأسلوب صيدلاني ودود")


# تهيئة العميل الجديد (يقرأ المفتاح تلقائياً من الذاكرة)
client = genai.Client()


def analyze_ingredients(ingredients_text: str, skin_type: str) -> dict:
    """تحليل كيميائي طبي للمكونات باستخدام موديل جيميناي الجديد."""

    prompt = f"""
    قم بتحليل قائمة المكونات التالية لمنتج تجميلي بناءً على نوع بشرة المستخدمة: '{skin_type}'.
    
    المكونات:
    {ingredients_text}
    """

    # استدعاء الموديل الجديد بالصيغة الحديثة
    response = client.models.generate_content(
        model='gemini-3.5-flash',
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AnalysisResponse,
        ),
    )

    # تحويل النص المستلم إلى قاموس بايثون
    import json
    return json.loads(response.text)
