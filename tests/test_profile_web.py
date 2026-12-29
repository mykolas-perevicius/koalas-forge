import asyncio
from unittest.mock import patch

from aiohttp.test_utils import TestClient, TestServer

from gui.koalas_forge_server import KoalasForgeServer
from src.core.profiles import plan, read_document


def test_page_plans_are_cli_plans():
    async def check():
        server = KoalasForgeServer()
        async with TestClient(TestServer(server.app)) as client:
            with patch('src.core.profiles.platform.system', return_value='Darwin'), \
                    patch('src.core.profiles.inventory', return_value=({'git'}, set(), {'git'})), \
                    patch('shutil.which', return_value='brew'), patch('subprocess.run') as run:
                ready = read_document('web-developer')
                for source in ('web-developer', ready):
                    response = await client.post('/api/plan', json=source)
                    assert response.status == 200
                    assert await response.json() == plan(ready)
                for bad in ['../local.json', {'packages': ['--something']}, {'command': 'anything'}]:
                    assert (await client.post('/api/plan', json=bad)).status == 400
                run.assert_not_called()
                assert server.installation_task is None
    asyncio.run(check())
