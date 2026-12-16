"""Extension entry point for image generation and text-to-speech."""

from bot.media_cog import MediaCog


async def setup(bot):
    await bot.add_cog(MediaCog(bot))
