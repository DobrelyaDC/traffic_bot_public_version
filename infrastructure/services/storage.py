import asyncio
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import aioboto3
import aiohttp
from aiogram import Bot
from aiogram.types import URLInputFile
from botocore.config import Config as BotocoreConfig
from tenacity import AsyncRetrying, stop_after_attempt, RetryError


class DynamicReader:
    def __init__(self, bot: Bot, stream: URLInputFile):
        self.stream = stream
        self.bot = bot

    async def __aenter__(self):
        self.session = await self.bot.session.create_session()
        resp = await self.session.get(
            self.stream.url,
            timeout=self.stream.timeout,
            raise_for_status=self.stream.chunk_size
        )
        self.stream = resp.content
        return self

    async def __aexit__(self, *args):
        await self.session.close()


async def wait_upload(url):
    try:
        async for attempt in AsyncRetrying(stop=stop_after_attempt(10)):
            with attempt:
                async with aiohttp.ClientSession() as session:
                    async with session.head(url) as response:
                        if response.status != 200:
                            await asyncio.sleep(0.1)
                            raise Exception(f"File {url} not available")
                        else:
                            print(f"File {url} ready for use")
                            break
    except RetryError:
        raise Exception(f"File {url} failed with retry error")


async def upload_media(bot: Bot, stream: URLInputFile, key: str, acl: str = 'public-read') -> str:
    from core_settings import settings

    session = aioboto3.Session()
    current_utc_time = datetime.now(ZoneInfo('UTC'))
    # add extra partitions
    key = os.path.join(f"year={current_utc_time.year}/month={current_utc_time.month}/day={current_utc_time.day}/{key}")

    async with session.client(
            's3',
            config=BotocoreConfig(
                s3={'addressing_style': 'virtual'},
                retries={"max_attempts": 15}
            ),
            region_name=settings.SPACES_REGION,
            endpoint_url=f'https://{settings.SPACES_REGION}.digitaloceanspaces.com',
            aws_access_key_id=settings.SPACES_KEY,
            aws_secret_access_key=settings.SPACES_SECRET
    ) as s3:
        async with DynamicReader(bot=bot, stream=stream) as rd:
            await s3.upload_fileobj(
                Bucket=settings.SPACES_BUCKET,
                Key=key,
                Fileobj=rd.stream,
                ExtraArgs={
                    "ACL": acl,
                }
            )
            url = f"https://{settings.SPACES_BUCKET}.{settings.SPACES_REGION}.cdn.digitaloceanspaces.com/{key}"
            await wait_upload(url)
            return url


async def upload_media_from_bot(bot: Bot, file_id, acl: str = 'public-read') -> str:
    from core_settings import settings

    session = aioboto3.Session()
    file_path = await bot.get_file(file_id)
    # Download the file
    file = await bot.download_file(file_path.file_path)

    new_path = file_path.file_path
    if "videos" in new_path and ".mp4" not in new_path.lower():
        new_path = new_path + ".mp4"
    elif "photos" in new_path and ".jpg" not in new_path.lower():
        new_path = new_path + ".jpg"
    elif "animations" in new_path and ".mp4" not in new_path.lower():
        new_path = new_path + ".mp4"

    new_path = new_path.replace('.MP4', '.mp4').replace('.JPG', '.jpg')

    # add extra partitions
    key = os.path.join(
        f"proxy_images/{file_path.file_unique_id}/{new_path}"
    )

    async with session.client(
            's3',
            config=BotocoreConfig(
                s3={'addressing_style': 'virtual'},
                retries={"max_attempts": 15}
            ),
            region_name=settings.SPACES_REGION,
            endpoint_url=f'https://{settings.SPACES_REGION}.digitaloceanspaces.com',
            aws_access_key_id=settings.SPACES_KEY,
            aws_secret_access_key=settings.SPACES_SECRET
    ) as s3:
        await s3.upload_fileobj(
            Bucket=settings.SPACES_BUCKET,
            Key=key,
            Fileobj=file,
            ExtraArgs={
                "ACL": acl,
            }
        )
        url = f"https://{settings.SPACES_BUCKET}.{settings.SPACES_REGION}.cdn.digitaloceanspaces.com/{key}"
        await wait_upload(url)
        return url
