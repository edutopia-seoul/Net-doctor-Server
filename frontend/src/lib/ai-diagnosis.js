export function aiSource(explanation, available) {
  if (explanation?.source === 'deterministic_fallback') return '서버 근거 제공 · AI Fallback';
  return available ? 'Ollama 생성 · 검증 통과' : 'AI 설명 사용 불가';
}

export function explanationLayers(explanation) {
  return (explanation?.affected_layers || []).map(layer => ({
    ...layer,
    affected: ['WARNING', 'CRITICAL'].includes(layer.assessment_status),
  }));
}

export function evidenceValue(value) {
  return value == null ? '미측정 / 제공되지 않음' : JSON.stringify(value, (_, item) => typeof item === 'number' && Number.isInteger(item) && !Number.isSafeInteger(item)
    ? '큰 정수 · 정확한 값은 원문 API 확인 필요' : item, 2);
}
