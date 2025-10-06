import asyncio
import google.generativeai as genai
from typing import List, Dict, Union, Optional
from datetime import datetime, timezone
import logging

from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class TokenCountingService:
    """
    Service for accurate token counting using Google's official methods
    with fallback estimation for reliability
    """

    def __init__(self, api_key: str = None, model_name: str = None):
        self.settings = get_settings()
        self.api_key = api_key or self.settings.gemini_api_key
        self.model_name = model_name or self.settings.gemini_model

        genai.configure(api_key=self.api_key)
        self.model = genai.GenerativeModel(self.model_name)

        self.INPUT_TOKEN_COST = 0.10 / 1_000_000
        self.OUTPUT_TOKEN_COST = 0.40 / 1_000_000

    async def count_tokens_official(self, content: Union[str, List[Dict]]) -> Dict:
        """
        Count tokens using Google's official count_tokens API

        Args:
            content: Either a string or list of message dicts in Gemini format

        Returns:
            Dict with token count and metadata
        """
        try:
            if isinstance(content, str):
                response = await asyncio.to_thread(self.model.count_tokens, content)
            elif isinstance(content, list):
                response = await asyncio.to_thread(self.model.count_tokens, content)
            else:
                raise ValueError(f"Unsupported content type: {type(content)}")

            result = {
                "total_tokens": response.total_tokens,
                "total_billable_characters": getattr(
                    response, "total_billable_characters", None
                ),
                "is_estimate": False,
                "method": "official_api",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

            logger.debug(f"Official token count: {response.total_tokens}")
            return result

        except Exception as e:
            logger.warning(
                f"Official token counting failed: {e}, falling back to estimation"
            )
            return await self._estimate_tokens_fallback(content)

    async def _estimate_tokens_fallback(self, content: Union[str, List[Dict]]) -> Dict:
        """
        Fallback token estimation when official API fails
        Uses Google's recommended estimation of ~4 characters per token
        """
        try:
            if isinstance(content, str):
                char_count = len(content)
            elif isinstance(content, list):
                char_count = sum(
                    len(str(part))
                    for msg in content
                    for part in msg.get("parts", [msg.get("content", "")])
                )
            else:
                char_count = len(str(content))

            estimated_tokens = max(1, char_count // 4)

            result = {
                "total_tokens": estimated_tokens,
                "character_count": char_count,
                "is_estimate": True,
                "method": "character_estimation",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

            logger.debug(
                f"Estimated token count: {estimated_tokens} (from {char_count} chars)"
            )
            return result

        except Exception as e:
            logger.error(f"Token estimation failed: {e}")
            return {
                "total_tokens": 1,  # Minimal fallback
                "is_estimate": True,
                "method": "minimal_fallback",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    async def count_conversation_tokens(
        self, history: List[Dict], new_message: str = None
    ) -> Dict:
        """
        Count tokens for a complete conversation context

        Args:
            history: List of previous messages in Gemini format
            new_message: Optional new message to add to count

        Returns:
            Dict with detailed token breakdown
        """
        try:
            full_content = history.copy()

            if new_message:
                full_content.append({"role": "user", "parts": [new_message]})

            token_data = await self.count_tokens_official(full_content)

            new_message_tokens = 0
            if new_message:
                new_msg_data = await self.count_tokens_official(new_message)
                new_message_tokens = new_msg_data["total_tokens"]

            return {
                "total_context_tokens": token_data["total_tokens"],
                "new_message_tokens": new_message_tokens,
                "history_tokens": token_data["total_tokens"] - new_message_tokens,
                "message_count": len(full_content),
                "is_estimate": token_data["is_estimate"],
                "method": token_data["method"],
                "timestamp": token_data["timestamp"],
            }

        except Exception as e:
            logger.error(f"Conversation token counting failed: {e}")
            return await self._estimate_tokens_fallback(
                history + ([new_message] if new_message else [])
            )

    def calculate_costs(self, input_tokens: int, output_tokens: int) -> Dict:
        """
        Calculate costs based on current Gemini 2.5 Flash-Lite pricing

        Args:
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens

        Returns:
            Dict with cost breakdown
        """
        input_cost = input_tokens * self.INPUT_TOKEN_COST
        output_cost = output_tokens * self.OUTPUT_TOKEN_COST
        total_cost = input_cost + output_cost

        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
            "input_cost": round(input_cost, 8),
            "output_cost": round(output_cost, 8),
            "total_cost": round(total_cost, 8),
            "cost_per_input_token": self.INPUT_TOKEN_COST,
            "cost_per_output_token": self.OUTPUT_TOKEN_COST,
            "model": self.model_name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    async def count_and_estimate_response_tokens(
        self, history: List[Dict], user_message: str
    ) -> Dict:
        """
        Count input tokens and estimate response size for context management

        Args:
            history: Conversation history
            user_message: New user message

        Returns:
            Dict with token analysis for context management
        """
        try:
            input_count = await self.count_conversation_tokens(history, user_message)

            estimated_response_tokens = min(
                200, max(50, input_count["new_message_tokens"] * 2)
            )

            total_estimated = (
                input_count["total_context_tokens"] + estimated_response_tokens
            )
            context_limit = self.settings.max_conversation_tokens

            return {
                "input_analysis": input_count,
                "estimated_response_tokens": estimated_response_tokens,
                "total_estimated_tokens": total_estimated,
                "context_limit": context_limit,
                "context_usage_percent": round(
                    (total_estimated / context_limit) * 100, 2
                ),
                "approaching_limit": total_estimated > (context_limit * 0.8),
                "exceeds_limit": total_estimated > context_limit,
                "recommended_action": self._get_context_recommendation(
                    total_estimated, context_limit
                ),
            }

        except Exception as e:
            logger.error(f"Token analysis failed: {e}")
            return {"error": str(e), "recommended_action": "use_recent_messages_only"}

    def _get_context_recommendation(self, estimated_tokens: int, limit: int) -> str:
        """Get recommendation for context management based on token count"""
        if estimated_tokens > limit:
            return "trim_context_aggressive"
        elif estimated_tokens > (limit * 0.9):
            return "trim_context_moderate"
        elif estimated_tokens > (limit * 0.8):
            return "trim_context_light"
        else:
            return "context_ok"

    async def batch_count_tokens(
        self, content_list: List[Union[str, List[Dict]]]
    ) -> List[Dict]:
        """
        Count tokens for multiple pieces of content efficiently

        Args:
            content_list: List of content to analyze

        Returns:
            List of token count results
        """
        tasks = [self.count_tokens_official(content) for content in content_list]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.warning(f"Batch token counting failed for item {i}: {result}")
                fallback = await self._estimate_tokens_fallback(content_list[i])
                processed_results.append(fallback)
            else:
                processed_results.append(result)

        return processed_results
