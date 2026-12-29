// A single ADK turn can include completed specialist and orchestrator events.
export async function readFinalReply(body, onActivity) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let finalReply = "";
  let preview, impact;

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    if (done) buffer += "\n\n";
    buffer = buffer.replaceAll("\r\n", "\n");

    // SSE events are separated by a blank line.
    let idx;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const dataLines = raw
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trim());
      if (!dataLines.length) continue;

      const event = JSON.parse(dataLines.join("\n"));
      if (event.error_message || event.error_code) {
        throw new Error(event.error_message || `Agent error: ${event.error_code}`);
      }
      const parts = event.content?.parts ?? [];
      for (const part of parts) {
        const call = part.functionCall ?? part.function_call;
        if (call?.name && !event.partial) onActivity?.(event.author, call.name, "Started", call.id);
        const tool = part.functionResponse ?? part.function_response;
        if (tool?.name && !event.partial) {
          const failed = tool.response?.error || tool.response?.status === "error" || tool.response?.error_type;
          onActivity?.(event.author, tool.name, failed ? "Error" : "Returned", tool.id);
        }
        if (tool?.name === "analyze_impact" && Array.isArray(tool.response?.nodes)) {
          impact = tool.response;
        }
        if (["preview_incident_change", "preview_recovery"].includes(tool?.name)) {
          preview = tool.response?.preview;
        }
      }
      if (parts.some((p) => p.functionCall || p.functionResponse || p.function_call || p.function_response)) continue;
      const reply = parts
        .filter((p) => !p.thought)
        .map((p) => p.text)
        .filter(Boolean)
        .join("\n");
      if (reply.trim() && event.content?.role !== "user" && !event.partial) {
        if (event.author && event.author !== "user") onActivity?.(event.author, "reply", "Received");
        finalReply = reply;
      }
    }
    if (done) break;
  }
  if (preview) return { preview };
  if (impact) return { impact, text: finalReply };
  if (!finalReply) throw new Error("The agent returned no answer.");
  return finalReply;
}
