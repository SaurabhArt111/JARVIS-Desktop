"""
Emoji module for NULL AI assistant that provides emoji functionality across different components.
This module helps standardize emoji usage in responses and ensures consistent emoji selection.
"""

class EmojiManager:
    # Common emojis categorized by type
    EMOJI_MAP = {
        # Feedback & status emojis
        "success": "✅",
        "error": "❌",
        "warning": "⚠️",
        "question": "❓",
        "loading": "⏳",
        "complete": "🏁",
        
        # Sentiment & emotion emojis
        "happy": "😊",
        "sad": "😢",
        "laugh": "😂",
        "love": "❤️",
        "confused": "😕",
        "surprised": "😮",
        "thinking": "🤔",
        "thumbsup": "👍",
        "thumbsdown": "👎",
        "rainbow": "🌈",
        
        # Topic-specific emojis
        "weather": "🌦️",
        "time": "⏰",
        "date": "📅",
        "music": "🎵",
        "video": "🎬",
        "food": "🍽️",
        "travel": "✈️",
        "news": "📰",
        "search": "🔍",
        "chat": "💬",
        "tech": "💻",
        "health": "🏥",
        "recipe": "🍲",
        "stock": "📈",
        "sport": "🏆",
        "book": "📚",
        "game": "🎮",
        "money": "💰",
        "phone": "📱",
        "email": "📧",
        "file": "📄",
        "folder": "📁",
        "chart": "📊",
        "camera": "📸",
        "mic": "🎤",
        
        # Action emojis
        "play": "▶️",
        "stop": "⏹️",
        "pause": "⏸️",
        "record": "⏺️",
        "send": "📤",
        "receive": "📥",
        "write": "✍️",
        "edit": "✏️",
        "save": "💾",
        "link": "🔗",
        "lock": "🔒",
        "unlock": "🔓",
        "download": "📥",
        "upload": "📤",
        "refresh": "🔄",
        "call": "📞",
        "wave": "👋",
        "sleep": "😴",
        "lol": "🤣",
        "smiley": "😊",
        "wink": "😉",
        "grin": "😄",
        "tongue": "👅",
        "sorrow": "😔",
        "sorry": "😔",
        "sunglasses": "😎",
        "cool": "😎",
        "work": "👨‍💻",
        "lightbulb": "💡",
        "robot": "🤖",
        "magic": "✨",
    }
    
    @classmethod
    def get_emoji(cls, key):
        """
        Get emoji by key name.
        
        Args:
            key (str): The key for the emoji.
            
        Returns:
            str: The emoji character or an empty string if not found.
        """
        return cls.EMOJI_MAP.get(key.lower(), "")
    
    @classmethod
    def add_emoji_to_response(cls, response, emoji_key):
        """
        Add emoji to the beginning of a response.
        
        Args:
            response (str): The response text.
            emoji_key (str): The key for the emoji.
            
        Returns:
            str: Response with emoji added.
        """
        emoji = cls.get_emoji(emoji_key)
        if emoji and response:
            return f"{emoji} {response}"
        return response
    
    @classmethod
    def insert_emoji_in_text(cls, text, emoji_key=None, emoji=None, random_position=True):
        """
        Insert emoji anywhere in the text.
        
        Args:
            text (str): The text to add emoji to.
            emoji_key (str, optional): The key for the emoji.
            emoji (str, optional): Direct emoji character.
            random_position (bool): Whether to insert at random position or not.
            
        Returns:
            str: Text with emoji inserted.
        """
        if not text:
            return text
            
        # Get the emoji either directly or by key
        if not emoji:
            if emoji_key:
                emoji = cls.get_emoji(emoji_key)
            else:
                return text
                
        if not emoji:
            return text
            
        # Split text into sentences
        sentences = text.split('. ')
        
        # If only one sentence or random_position is False, insert in the first sentence
        if len(sentences) <= 1 or not random_position:
            words = sentences[0].split()
            if not words:
                return f"{emoji} {text}"
                
            # Insert after a random word but not at the very beginning
            import random
            position = random.randint(1, max(1, len(words) - 1))
            words.insert(position, emoji)
            sentences[0] = ' '.join(words)
        else:
            # Choose a random sentence (but not the first or last) to insert emoji
            import random
            sentence_idx = random.randint(1, len(sentences) - 1) if len(sentences) > 2 else 0
            words = sentences[sentence_idx].split()
            if not words:
                sentences[sentence_idx] = f"{emoji} {sentences[sentence_idx]}"
            else:
                position = random.randint(0, len(words) - 1)
                words.insert(position, emoji)
                sentences[sentence_idx] = ' '.join(words)
                
        return '. '.join(sentences)
    
    @classmethod
    def get_topic_emoji(cls, query):
        """
        Determine appropriate emoji based on query content.
        
        Args:
            query (str): The user query.
            
        Returns:
            str: The most appropriate emoji for the query.
        """
        query = query.lower()
        
        # Map different topics to appropriate emojis
        if "thank" in query or "thanks" in query:
            return cls.get_emoji("happy")
        elif "help" in query or "assist" in query:
            return cls.get_emoji("thumbsup")
        elif "weather" in query:
            return cls.get_emoji("weather")
        elif any(term in query for term in ["time", "hour", "minute"]):
            return cls.get_emoji("time")
        elif any(term in query for term in ["date", "day", "month", "year", "calendar"]):
            return cls.get_emoji("date")
        elif any(term in query for term in ["sad", "unhappy", "depressed"]):
            return cls.get_emoji("rainbow")
        elif any(term in query for term in ["joke", "funny", "laugh"]):
            return cls.get_emoji("laugh")
        elif any(term in query for term in ["music", "song", "playlist", "audio"]):
            return cls.get_emoji("music")
        elif "news" in query:
            return cls.get_emoji("news")
        elif any(term in query for term in ["food", "eat", "restaurant", "recipe"]):
            return cls.get_emoji("food")
        elif any(term in query for term in ["travel", "trip", "journey", "flight"]):
            return cls.get_emoji("travel")
        elif any(term in query for term in ["stock", "market", "investment"]):
            return cls.get_emoji("stock")
        elif any(term in query for term in ["sport", "game", "match", "team"]):
            return cls.get_emoji("sport")
        elif any(term in query for term in ["movie", "film", "watch", "series"]):
            return cls.get_emoji("video")
        elif any(term in query for term in ["tech", "technology", "computer", "software"]):
            return cls.get_emoji("tech")
        elif any(term in query for term in ["health", "doctor", "medical", "disease"]):
            return cls.get_emoji("health")
        elif "search" in query:
            return cls.get_emoji("search")
        elif any(term in query for term in ["book", "read", "story", "novel"]):
            return cls.get_emoji("book")
        elif any(term in query for term in ["game", "play", "gaming"]):
            return cls.get_emoji("game")
        elif any(term in query for term in ["lol", "laugh", "funny"]):
            return cls.get_emoji("lol")
        elif any(term in query for term in ["smiley", "smile", "happy"]):
            return cls.get_emoji("smiley")
        elif any(term in query for term in ["wink", "winking"]):
            return cls.get_emoji("wink")
        elif any(term in query for term in ["grin", "grinning"]):
            return cls.get_emoji("grin")
        elif any(term in query for term in ["tongue", "tounge"]):
            return cls.get_emoji("tongue")
        elif any(term in query for term in ["sorrow", "sad", "depressed"]):
            return cls.get_emoji("sorrow")
        elif any(term in query for term in ["sorry", "apologize", "apology"]):
            return cls.get_emoji("sorry")
        elif any(term in query for term in ["sunglasses", "cool", "cooling"]):
            return cls.get_emoji("sunglasses")
        elif any(term in query for term in ["money", "finance", "budget", "cost"]):
            return cls.get_emoji("money")
        elif any(term in query for term in ["idea", "thinking", "brain"]):
            return cls.get_emoji("lightbulb")
        else:
            return cls.get_emoji("chat")
    
    @classmethod
    def enrich_json_response(cls, json_data, preserve_original=True):
        """
        Add emojis to responses in a JSON chat log.
        
        Args:
            json_data (list): List of message dictionaries.
            preserve_original (bool): Whether to preserve original content.
            
        Returns:
            list: Enriched JSON data with emojis.
        """
        enriched_data = []
        
        for entry in json_data:
            enriched_entry = entry.copy()
            
            if entry.get("role") == "assistant" and "content" in entry:
                content = entry["content"]
                query = ""
                
                # Find the most recent user query to determine context
                for i in range(len(json_data) - 1, -1, -1):
                    if json_data[i].get("role") == "user" and i < json_data.index(entry):
                        query = json_data[i].get("content", "")
                        break
                
                # Get appropriate emoji
                emoji = cls.get_topic_emoji(query)
                
                # Check if content already has an emoji
                has_emoji = any(e in content for e in cls.EMOJI_MAP.values())
                
                if not has_emoji:
                    # With 60% probability insert emoji in text, otherwise add at beginning
                    import random
                    if random.random() < 0.6:
                        enriched_content = cls.insert_emoji_in_text(content, emoji=emoji)
                    else:
                        enriched_content = f"{emoji} {content}"
                    
                    if preserve_original:
                        enriched_entry["original_content"] = content
                        
                    enriched_entry["content"] = enriched_content
            
            enriched_data.append(enriched_entry)
        
        return enriched_data

# Testing the module if run directly
if __name__ == "__main__":
    # Test emoji retrieval
    print(f"Success emoji: {EmojiManager.get_emoji('success')}")
    print(f"Weather emoji: {EmojiManager.get_emoji('weather')}")
    
    # Test adding emoji to response
    response = "This is a test response"
    print(EmojiManager.add_emoji_to_response(response, "success"))
    
    # Test topic detection with simpler queries that don't use escaped quotes
    print(f'Emoji for weather query: {EmojiManager.get_topic_emoji("What is the weather like?")}')
    print(f'Emoji for joke query: {EmojiManager.get_topic_emoji("Tell me a joke")}')
    print(f'Emoji for music query: {EmojiManager.get_topic_emoji("Play some music")}') 