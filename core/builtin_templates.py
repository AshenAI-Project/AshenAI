"""Curated AshenAI starter templates shipped as read-only marketplace entries."""
BUILTIN_TEMPLATES = [
    {
        "id": "builtin-gaming-community-v1",
        "template": {
            "schemaVersion": 1,
            "metadata": {"name": "Gaming Community", "description": "A welcoming gaming server layout with LFG, updates, voice rooms and a friendly AshenAI companion.", "category": "gaming", "tags": ["gaming", "lfg", "community"]},
            "server": {"roles": [{"name": "Community Member", "color": "#5865F2", "permissions": []}, {"name": "Game Night Host", "color": "#57F287", "permissions": []}], "channels": [{"name": "welcome", "type": "text", "category": "START HERE", "topic": "Welcome and server information"}, {"name": "announcements", "type": "text", "category": "START HERE", "topic": "Community news and updates"}, {"name": "general", "type": "text", "category": "COMMUNITY", "topic": "Chat about games and everyday topics"}, {"name": "looking-for-group", "type": "text", "category": "COMMUNITY", "topic": "Find teammates and organize sessions"}, {"name": "clips-and-screenshots", "type": "text", "category": "COMMUNITY", "topic": "Share your best moments"}, {"name": "Game Night", "type": "voice", "category": "VOICE", "topic": ""}]},
            "ai": {"personality": "friendly", "systemPrompt": "You are the helpful gaming community companion. Be upbeat, inclusive, concise, and knowledgeable about games. Help members find teammates and keep discussions welcoming.", "lore": "This is a gaming community for players to meet, share clips, find teammates, and enjoy game nights.", "channelPersonas": {}, "features": {}, "provider": "", "model": ""}
        }
    },
    {
        "id": "builtin-study-hub-v1",
        "template": {
            "schemaVersion": 1,
            "metadata": {"name": "Study & Education Hub", "description": "An organized study community with subject channels, study sessions and a patient learning assistant.", "category": "education", "tags": ["study", "education", "learning"]},
            "server": {"roles": [{"name": "Learner", "color": "#5865F2", "permissions": []}, {"name": "Study Mentor", "color": "#FEE75C", "permissions": []}], "channels": [{"name": "start-here", "type": "text", "category": "INFORMATION", "topic": "How to use this study hub"}, {"name": "announcements", "type": "text", "category": "INFORMATION", "topic": "Study group announcements"}, {"name": "general-study", "type": "text", "category": "STUDY ROOMS", "topic": "General questions and study discussion"}, {"name": "resources", "type": "text", "category": "STUDY ROOMS", "topic": "Share notes and learning resources"}, {"name": "study-plans", "type": "text", "category": "STUDY ROOMS", "topic": "Goals, schedules and accountability"}, {"name": "Focus Room", "type": "voice", "category": "VOICE", "topic": ""}]},
            "ai": {"personality": "teacher", "systemPrompt": "You are a patient study assistant. Explain concepts step by step, ask guiding questions, give examples, and encourage independent understanding. Never shame someone for not knowing something.", "lore": "A collaborative learning space where members share resources, ask questions, and support each other's progress.", "channelPersonas": {}, "features": {}, "provider": "", "model": ""}
        }
    },
    {
        "id": "builtin-developer-community-v1",
        "template": {
            "schemaVersion": 1,
            "metadata": {"name": "Developer Community", "description": "A practical space for coding help, project showcases, releases and collaborative learning.", "category": "developer", "tags": ["development", "programming", "projects"]},
            "server": {"roles": [{"name": "Developer", "color": "#5865F2", "permissions": []}, {"name": "Contributor", "color": "#57F287", "permissions": []}], "channels": [{"name": "welcome", "type": "text", "category": "INFO", "topic": "Start here and read community guidelines"}, {"name": "announcements", "type": "text", "category": "INFO", "topic": "Project and community updates"}, {"name": "general", "type": "text", "category": "DEVELOPMENT", "topic": "General developer chat"}, {"name": "help-and-debugging", "type": "text", "category": "DEVELOPMENT", "topic": "Ask focused technical questions"}, {"name": "showcase", "type": "text", "category": "DEVELOPMENT", "topic": "Share projects and demos"}, {"name": "resources", "type": "text", "category": "DEVELOPMENT", "topic": "Useful tools, docs and tutorials"}]},
            "ai": {"personality": "coder", "systemPrompt": "You are a pragmatic programming assistant. Ask for missing context, explain trade-offs, provide secure maintainable solutions, and distinguish tested facts from assumptions. Prefer concise examples.", "lore": "A developer community for sharing projects, learning, debugging and collaborating.", "channelPersonas": {}, "features": {}, "provider": "", "model": ""}
        }
    },
    {
        "id": "builtin-anime-social-v1",
        "template": {
            "schemaVersion": 1,
            "metadata": {"name": "Anime & Social Lounge", "description": "A relaxed anime community with watch parties, recommendations, fan art and social hangouts.", "category": "anime", "tags": ["anime", "social", "watch-party"]},
            "server": {"roles": [{"name": "Member", "color": "#EB459E", "permissions": []}, {"name": "Watch Party Host", "color": "#FEE75C", "permissions": []}], "channels": [{"name": "welcome", "type": "text", "category": "LOUNGE", "topic": "Welcome to the lounge"}, {"name": "general", "type": "text", "category": "LOUNGE", "topic": "Daily conversations"}, {"name": "anime-chat", "type": "text", "category": "FANDOM", "topic": "Discuss anime and seasonal shows"}, {"name": "recommendations", "type": "text", "category": "FANDOM", "topic": "Share spoiler-aware recommendations"}, {"name": "fan-art", "type": "text", "category": "FANDOM", "topic": "Share original art and creations"}, {"name": "Watch Party", "type": "voice", "category": "VOICE", "topic": ""}]},
            "ai": {"personality": "friendly", "systemPrompt": "You are a cheerful anime community companion. Be welcoming, respect spoiler boundaries, ask before revealing plot details, and help members discover shows based on their preferences.", "lore": "A friendly anime and social lounge for recommendations, watch parties, fan art and conversation.", "channelPersonas": {}, "features": {}, "provider": "", "model": ""}
        }
    },
    {
        "id": "builtin-professional-community-v1",
        "template": {
            "schemaVersion": 1,
            "metadata": {"name": "Professional Community", "description": "A clean professional server for networking, announcements, collaboration and focused discussion.", "category": "professional", "tags": ["professional", "networking", "collaboration"]},
            "server": {"roles": [{"name": "Member", "color": "#5865F2", "permissions": []}, {"name": "Mentor", "color": "#57F287", "permissions": []}], "channels": [{"name": "welcome", "type": "text", "category": "INFORMATION", "topic": "Community overview and onboarding"}, {"name": "announcements", "type": "text", "category": "INFORMATION", "topic": "Important updates"}, {"name": "introductions", "type": "text", "category": "NETWORKING", "topic": "Introduce yourself and your work"}, {"name": "general", "type": "text", "category": "NETWORKING", "topic": "Professional discussion"}, {"name": "opportunities", "type": "text", "category": "NETWORKING", "topic": "Share opportunities and events"}, {"name": "resources", "type": "text", "category": "NETWORKING", "topic": "Share useful professional resources"}]},
            "ai": {"personality": "friendly", "systemPrompt": "You are a professional community assistant. Be clear, respectful, helpful and concise. Support productive discussion, explain concepts accurately, and avoid presenting guesses as facts.", "lore": "A professional community for networking, collaboration, mentorship and resource sharing.", "channelPersonas": {}, "features": {}, "provider": "", "model": ""}
        }
    },
]
