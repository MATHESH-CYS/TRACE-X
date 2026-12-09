"""Isolated model-serving HTTP wrapper for CyberTrace AI (Gemma 4 12B + LoRA adapter).
Business logic, case management, evidence storage, and authorization remain in the Rust backend.
"""
import os
from typing import Any
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

MODEL_ID = os.getenv("GEMMA_BASE_MODEL", "google/gemma-4-12B")
ADAPTER_PATH = os.getenv("GEMMA_ADAPTER_PATH", "")

app = FastAPI(title="CyberTrace Gemma 4 12B Inference Service", version="0.1.0")
_pipeline_state: dict[str, Any] = {"loaded": False, "error": "Model not loaded yet"}


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str = MODEL_ID
    messages: list[ChatMessage]
    max_tokens: int = 1024
    temperature: float = 0.1


@app.on_event("startup")
def load_model() -> None:
    if os.getenv("SKIP_MODEL_LOAD", "false").lower() == "true":
        _pipeline_state["error"] = "SKIP_MODEL_LOAD=true"
        return
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
        from peft import PeftModel

        bnb_config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16)
        tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
        base_model = AutoModelForCausalLM.from_pretrained(
            MODEL_ID, quantization_config=bnb_config, device_map="auto"
        )
        model = PeftModel.from_pretrained(base_model, ADAPTER_PATH) if ADAPTER_PATH else base_model
        model.eval()
        _pipeline_state.update({"loaded": True, "tokenizer": tokenizer, "model": model, "error": None})
    except Exception as exc:
        _pipeline_state.update({"loaded": False, "error": str(exc)})


@app.get("/health")
def health() -> dict[str, Any]:
    return {"loaded": _pipeline_state["loaded"], "model": MODEL_ID, "error": _pipeline_state["error"]}


@app.post("/v1/chat/completions")
def chat_completions(req: ChatCompletionRequest) -> dict[str, Any]:
    if not _pipeline_state["loaded"]:
        raise HTTPException(status_code=503, detail=_pipeline_state["error"] or "Model unavailable")

    tokenizer = _pipeline_state["tokenizer"]
    model = _pipeline_state["model"]
    prompt = "\n".join(f"{m.role.upper()}: {m.content}" for m in req.messages) + "\nASSISTANT:"
    inputs = tokenizer(prompt, return_tensors="pt").to(model.device)
    outputs = model.generate(**inputs, max_new_tokens=req.max_tokens, do_sample=req.temperature > 0)
    generated = tokenizer.decode(outputs[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
    return {
        "model": MODEL_ID,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": generated}}],
    }
