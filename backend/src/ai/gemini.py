import os
import asyncio
import google.generativeai as genai
from typing import List, Dict, Optional, Tuple
from .base import AIPlatform


class Gemini(AIPlatform):
    def __init__(self, api_key: str, system_prompt: str = None):
        self.api_key = api_key
        self.system_prompt = system_prompt
        genai.configure(api_key=self.api_key)

        # See more models at: https://ai.google.dev/gemini-api/docs/models
        self.model = genai.GenerativeModel("gemini-2.5-flash-lite")

    def chat(self, prompt: str) -> str:
        """Simple chat without history (legacy compatibility)"""
        if self.system_prompt:
            prompt = f"{self.system_prompt}\n\n{prompt}"

        response = self.model.generate_content(prompt)
        return response.text

    def chat_with_history(
        self, message: str, history: Optional[List[Dict[str, any]]] = None
    ) -> str:
        """
        Chat with conversation history

        Args:
            message: User's message
            history: List of previous messages in format:
                     [{"role": "user|model", "parts": ["content"]}]

        Returns:
            AI response text
        """
        try:
            if not history:
                return self.chat(message)

            processed_history = []

            if self.system_prompt and not any(
                msg.get("role") == "user"
                and "system" in str(msg.get("parts", [""])[0]).lower()
                for msg in history[:1]
            ):
                processed_history.append(
                    {"role": "user", "parts": [self.system_prompt]}
                )
                processed_history.append(
                    {
                        "role": "model",
                        "parts": ["I understand. I'll follow those instructions."],
                    }
                )

            processed_history.extend(history)

            chat = self.model.start_chat(history=processed_history)
            response = chat.send_message(message)

            return response.text

        except Exception as e:
            print(
                f"Warning: Chat with history failed ({e}), falling back to simple chat"
            )
            return self.chat(message)

    async def chat_with_token_tracking(
        self, message: str, history: Optional[List[Dict[str, any]]] = None
    ) -> Tuple[str, Dict]:
        """
        Chat with official token counting and tracking

        Args:
            message: User's message
            history: List of previous messages

        Returns:
            Tuple of (response_text, token_usage_data)
        """
        try:
            input_content = []
            if history:
                input_content.extend(history)

            input_content.append({"role": "user", "parts": [message]})

            input_token_count = await self._count_tokens_async(input_content)

            response_text = self.chat_with_history(message, history)

            output_token_count = await self._count_tokens_async(response_text)

            usage_data = {
                "input_tokens": input_token_count.get("total_tokens", 0),
                "output_tokens": output_token_count.get("total_tokens", 0),
                "total_tokens": input_token_count.get("total_tokens", 0)
                + output_token_count.get("total_tokens", 0),
                "input_method": input_token_count.get("method", "unknown"),
                "output_method": output_token_count.get("method", "unknown"),
                "is_estimated": input_token_count.get("is_estimate", True)
                or output_token_count.get("is_estimate", True),
                "model": "gemini-2.5-flash-lite",
                "context_messages": len(history) if history else 0,
            }

            return response_text, usage_data

        except Exception as e:
            print(f"Error in token tracking chat: {e}")
            response_text = self.chat_with_history(message, history)
            estimated_input = (
                len(str(input_content)) // 4
                if "input_content" in locals()
                else len(message) // 4
            )
            estimated_output = len(response_text) // 4

            usage_data = {
                "input_tokens": estimated_input,
                "output_tokens": estimated_output,
                "total_tokens": estimated_input + estimated_output,
                "input_method": "fallback_estimation",
                "output_method": "fallback_estimation",
                "is_estimated": True,
                "model": "gemini-2.5-flash-lite",
                "error": str(e),
            }

            return response_text, usage_data

    async def _count_tokens_async(self, content) -> Dict:
        """
        Async wrapper for official token counting

        Args:
            content: Text or list of messages to count

        Returns:
            Dict with token count and metadata
        """
        try:
            response = await asyncio.to_thread(self.model.count_tokens, content)

            return {
                "total_tokens": response.total_tokens,
                "total_billable_characters": getattr(
                    response, "total_billable_characters", None
                ),
                "is_estimate": False,
                "method": "official_api",
            }
        except Exception as e:
            print(f"Official token counting failed: {e}, using estimation")
            if isinstance(content, str):
                char_count = len(content)
            elif isinstance(content, list):
                char_count = sum(
                    len(str(part))
                    for msg in content
                    for part in msg.get("parts", [str(msg)])
                )
            else:
                char_count = len(str(content))

            return {
                "total_tokens": max(1, char_count // 4),
                "character_count": char_count,
                "is_estimate": True,
                "method": "character_estimation",
                "error": str(e),
            }

    def count_tokens_sync(self, content) -> Dict:
        """
        Synchronous token counting for immediate use

        Args:
            content: Text or list of messages to count

        Returns:
            Dict with token count and metadata
        """
        try:
            response = self.model.count_tokens(content)
            return {
                "total_tokens": response.total_tokens,
                "total_billable_characters": getattr(
                    response, "total_billable_characters", None
                ),
                "is_estimate": False,
                "method": "official_api",
            }
        except Exception as e:
            if isinstance(content, str):
                char_count = len(content)
            elif isinstance(content, list):
                char_count = sum(
                    len(str(part))
                    for msg in content
                    for part in msg.get("parts", [str(msg)])
                )
            else:
                char_count = len(str(content))

            return {
                "total_tokens": max(1, char_count // 4),
                "character_count": char_count,
                "is_estimate": True,
                "method": "character_estimation_sync",
                "error": str(e),
            }

    async def stream_chat_with_history(
        self, message: str, history: Optional[List[Dict[str, any]]] = None
    ):
        """
        Stream chat response with conversation history

        Args:
            message: User's message
            history: List of previous messages

        Yields:
            Response chunks as they become available
        """
        try:
            if not history:
                async for chunk in self._stream_simple_chat(message):
                    yield chunk
                return

            processed_history = []

            if self.system_prompt and not any(
                msg.get("role") == "user"
                and "system" in str(msg.get("parts", [""])[0]).lower()
                for msg in history[:1]
            ):
                processed_history.append(
                    {"role": "user", "parts": [self.system_prompt]}
                )
                processed_history.append(
                    {
                        "role": "model",
                        "parts": ["I understand. I'll follow those instructions."],
                    }
                )

            processed_history.extend(history)

            chat = self.model.start_chat(history=processed_history)
            response = chat.send_message(message, stream=True)

            for chunk in response:
                if chunk.text:
                    yield chunk.text

        except Exception as e:
            print(
                f"Warning: Streaming with history failed ({e}), falling back to simple streaming"
            )
            async for chunk in self._stream_simple_chat(message):
                yield chunk

    async def _stream_simple_chat(self, message: str):
        """Stream simple chat without history"""
        try:
            prompt = message
            if self.system_prompt:
                prompt = f"{self.system_prompt}\n\n{message}"

            response = self.model.generate_content(prompt, stream=True)
            for chunk in response:
                if chunk.text:
                    yield chunk.text

        except Exception as e:
            print(f"Error in streaming: {e}")
            try:
                full_response = self.chat(message)
                words = full_response.split()
                for i in range(0, len(words), 3):  # 3 words per chunk
                    chunk = " ".join(words[i : i + 3])
                    if i + 3 < len(words):
                        chunk += " "
                    yield chunk
                    await asyncio.sleep(0.05)  # Small delay between chunks
            except Exception as fallback_error:
                yield f"Error generating response: {fallback_error}"

    def get_token_count(self, text: str) -> int:
        """Legacy method - estimate token count for text"""
        return int(len(text.split()) * 1.3)
