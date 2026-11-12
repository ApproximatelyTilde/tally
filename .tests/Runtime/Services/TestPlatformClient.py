import base64                          as Base64Library
import hashlib                         as HashLibrary
import hmac                            as HMACLibrary
import json                            as JSONLibrary
import typing                          as Typing
import unittest.mock                   as MockLibrary
import pytest                          as Pytest
import Runtime.Services.PlatformClient as PlatformClient

class TestPlatformClient:
    def TestEncodeBase64URL(self) -> None:
        InputBytes  : bytes = b"Tally Testing String Value"
        EncodedValue: str   = PlatformClient.EncodeBase64URL(InputBytes)
        assert ("=" not in EncodedValue)

        DecodedBytes: bytes = Base64Library.urlsafe_b64decode(EncodedValue + "==")
        assert (DecodedBytes == InputBytes)

    def TestGenerateServiceTokenStructureAndSignature(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://127.0.0.1:8000", SecretKey = "TestSecretKeyPlatform12345")
        ServiceToken  : str                                = ClientInstance.GenerateServiceToken(Subject = "TallyTest", Role = "Tester")
        TokenParts    : list[str]                          = ServiceToken.split(".")
        assert (len(TokenParts) == 3)

        HeaderJSON : dict[str, str] = JSONLibrary.loads(Base64Library.urlsafe_b64decode(TokenParts[0] + "==").decode("utf-8"))
        assert (HeaderJSON["alg"] == "HS256")
        assert (HeaderJSON["typ"] == "JWT")

        PayloadJSON: dict[str, str] = JSONLibrary.loads(Base64Library.urlsafe_b64decode(TokenParts[1] + "==").decode("utf-8"))
        assert (PayloadJSON["sub"] == "TallyTest")
        assert (PayloadJSON["role"] == "Tester")
        assert ("iat" in PayloadJSON)
        assert ("exp" in PayloadJSON)

        SigningInput: str   = f"{TokenParts[0]}.{TokenParts[1]}"
        HMACDigest  : bytes = HMACLibrary.new("TestSecretKeyPlatform12345".encode("utf-8"), SigningInput.encode("utf-8"), HashLibrary.sha256).digest()
        ExpectedSig : str   = PlatformClient.EncodeBase64URL(HMACDigest)
        assert (TokenParts[2] == ExpectedSig)

    def TestGetDefaultHeaders(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://127.0.0.1:8000", SecretKey = "TestSecretKeyPlatform12345")
        Headers       : dict[str, str]                     = ClientInstance.GetDefaultHeaders()
        assert ("Authorization" in Headers)
        assert (Headers["Authorization"].startswith("Bearer "))
        assert (Headers["Accept"] == "application/json")

    @Pytest.mark.asyncio
    async def TestFetchSubclassDetails(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://127.0.0.1:8000", SecretKey = "TestSecretKeyPlatform12345")
        MockResponse: MockLibrary.MagicMock = MockLibrary.MagicMock()
        MockResponse.status_code                           = 200
        MockResponse.json.return_value                     = {
            "name"     : "Berserker",
            "className": "Barbarian",
            "source"   : "PHB"
        }

        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            SubclassResult: Typing.Optional[dict[str, Typing.Any]] = await ClientInstance.FetchSubclassDetails("Berserker", Source = "PHB")
            assert (SubclassResult is not None)
            assert (SubclassResult.get("name") == "Berserker")
            MockGet.assert_called_once()
            ArgsList, KwargsDict = MockGet.call_args
            assert (ArgsList[0] == "Characters/Rules/Subclasses/Berserker")
            assert (KwargsDict["params"] == {"Source": "PHB"})

        await ClientInstance.Close()

    @Pytest.mark.asyncio
    async def TestCompanionEntityAndStatePersistenceEndpoints(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://127.0.0.1:8000", SecretKey = "TestSecretKeyPlatform12345")
        MockCompResponse: MockLibrary.MagicMock = MockLibrary.MagicMock()
        MockCompResponse.status_code  = 200
        MockCompResponse.json.return_value = [{"ID": "comp-1", "Name": "Survey Drone", "EntityType": "Companion", "GameSystem": "MGT2E"}]
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockCompResponse) as MockGet:
            Comps: Typing.Any = await ClientInstance.FetchCharacterCompanions("char-99")
            assert (len(Comps) == 1)
            assert (Comps[0]["Name"] == "Survey Drone")
            assert (MockGet.call_args[0][0] == "Characters/char-99/Companions")

        MockPatchResponse: MockLibrary.MagicMock = MockLibrary.MagicMock()
        MockPatchResponse.status_code  = 200
        MockPatchResponse.json.return_value = {"ID": "char-99", "DetailData": {"Currency": {
            "Credits": 900
        }}}
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "patch", return_value = MockPatchResponse) as MockPatch:
            Updated: Typing.Any = await ClientInstance.PersistCharacterState("char-99", {"DetailData": {"Currency": {
                "Credits": 900
            }}})
            assert (Updated is not None)
            assert (Updated["DetailData"]["Currency"]["Credits"] == 900)
            assert (MockPatch.call_args[0][0] == "Characters/char-99/State")

        MockEntityResponse: MockLibrary.MagicMock = MockLibrary.MagicMock()
        MockEntityResponse.status_code  = 200
        MockEntityResponse.json.return_value = [{"ID": "other-1", "Name": "Imperial Patrol", "EntityType": "Other", "GameSystem": "MGT2E", "Owner": {
            "ID"       : "user-1",
            "DiscordID": "12345"
        }}]
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockEntityResponse) as MockGetEntity:
            Others: Typing.Any = await ClientInstance.FetchCharactersByEntityType("Other", GameSystem = "MGT2E")
            assert (len(Others) == 1)
            assert (MockGetEntity.call_args[0][0] == "Characters")
            assert (MockGetEntity.call_args[1]["params"] == {"EntityType": "Other", "GameSystem": "MGT2E"})
            ResolvedOwner: Typing.Any = await ClientInstance.ResolvePlatformUserIDByDiscordID("12345")
            assert (ResolvedOwner == "user-1")

        MockPostResponse: MockLibrary.MagicMock = MockLibrary.MagicMock()
        MockPostResponse.status_code  = 200
        MockPostResponse.json.return_value = {
            "ID"               : "comp-1",
            "ParentCharacterID": "char-99",
            "EntityType"       : "Companion"
        }
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "post", return_value = MockPostResponse) as MockPost:
            Linked: Typing.Any = await ClientInstance.LinkOrCreateCompanion("char-99", CompanionID = "comp-1", EntityType = "Companion")
            assert (Linked["ParentCharacterID"] == "char-99")
            assert (MockPost.call_args[0][0] == "Characters/char-99/Companions")

            Transferred: Typing.Any = await ClientInstance.TransferCharacterEntity("comp-1", {"OwnerID": "user-2", "ParentCharacterID": None})
            assert (Transferred["ID"] == "comp-1")
            assert (MockPost.call_args[0][0] == "Characters/comp-1/Transfer")
            assert (MockPost.call_args[1]["json"] == {"OwnerID": "user-2", "ParentCharacterID": None})

        await ClientInstance.Close()

    @Pytest.mark.asyncio
    async def TestPascalCaseRulesAndQueryParameters(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://localhost:8000/_Internal/", SecretKey = "TestSecretKeyPlatform12345")
        MockResponse  : MockLibrary.MagicMock              = MockLibrary.MagicMock()
        MockResponse.status_code                           = 200

        MockResponse.json.return_value = {
            "Query"  : "Fire",
            "Results": {}
        }
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            await ClientInstance.SearchCompendium("Fire", Category = "Spells", Limit = 10)
            assert (MockGet.call_args[0][0] == "Characters/Rules/Library/Search")
            assert (MockGet.call_args[1]["params"] == {"Query": "Fire", "Limit": 10, "Category": "Spells"})

            await ClientInstance.FetchEntityRulesData("Spells", "Fireball", Source = "PHB")
            assert (MockGet.call_args[0][0] == "Characters/Rules/Spells/Fireball")
            assert (MockGet.call_args[1]["params"] == {"Source": "PHB"})

            await ClientInstance.FetchFeatDetails("Sharpshooter", Source = "PHB")
            assert (MockGet.call_args[0][0] == "Characters/Rules/Feats/Sharpshooter")
            assert (MockGet.call_args[1]["params"] == {"Source": "PHB"})

        MockResponse.json.return_value = {
            "SpellcastingAbility": "INT"
        }
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            AbilityResult: Typing.Optional[str] = await ClientInstance.FetchSpellcastingAbility("Wizard", SubclassName = "Evoker")
            assert (AbilityResult == "INT")
            assert (MockGet.call_args[0][0] == "Characters/Rules/SpellcastingAbility")
            assert (MockGet.call_args[1]["params"] == {"ClassName": "Wizard", "SubclassName": "Evoker"})

        MockResponse.json.return_value = []
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            await ClientInstance.FetchAliases("Server", OwnerID = "user-1", ServerID = "guild-1")
            assert (MockGet.call_args[0][0] == "Aliases")
            assert (MockGet.call_args[1]["params"] == {"Scope": "Server", "OwnerID": "user-1", "ServerID": "guild-1"})

            await ClientInstance.FetchSnippets("User", OwnerID = "user-1")
            assert (MockGet.call_args[0][0] == "Snippets")
            assert (MockGet.call_args[1]["params"] == {"Scope": "User", "OwnerID": "user-1"})

        MockResponse.json.return_value = {}
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            await ClientInstance.FetchUserVariables("user-1", Name = "hp")
            assert (MockGet.call_args[0][0] == "Variables/User/user-1")
            assert (MockGet.call_args[1]["params"] == {"Name": "hp"})

            await ClientInstance.FetchServerVariables("guild-1", Name = "svar")
            assert (MockGet.call_args[0][0] == "Variables/Server/guild-1")
            assert (MockGet.call_args[1]["params"] == {"Name": "svar"})

        await ClientInstance.Close()

    @Pytest.mark.asyncio
    async def TestBaseURLResolutionWithInternalAndZibellPrefixes(self) -> None:
        URLPairs: list[tuple[str, str]] = [
            ("http://localhost:8000/_Internal/", "http://localhost:8000/_Internal/Characters/Rules/DataStore"),
            ("http://localhost:8000/_Internal", "http://localhost:8000/_Internal/Characters/Rules/DataStore"),
            ("https://internal.example.com/zibell/", "https://internal.example.com/zibell/Characters/Rules/DataStore"),
            ("https://internal.example.com/zibell", "https://internal.example.com/zibell/Characters/Rules/DataStore")
        ]
        for BaseURLValue, ExpectedURL in URLPairs:
            ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = BaseURLValue, SecretKey = "TestSecretKeyPlatform12345")
            BuiltRequest  : Typing.Any                         = ClientInstance.HTTPClient.build_request("GET", "Characters/Rules/DataStore")
            assert (str(BuiltRequest.url) == ExpectedURL)
            await ClientInstance.Close()

    @Pytest.mark.asyncio
    async def TestRemainingMigratedRoutes(self) -> None:
        ClientInstance: PlatformClient.TallyPlatformClient = PlatformClient.TallyPlatformClient(BaseURL = "http://localhost:8000/_Internal/", SecretKey = "TestSecretKeyPlatform12345")
        MockResponse  : MockLibrary.MagicMock              = MockLibrary.MagicMock()
        MockResponse.status_code                           = 200
        MockResponse.json.return_value                     = {}

        with MockLibrary.patch.object(ClientInstance.HTTPClient, "get", return_value = MockResponse) as MockGet:
            await ClientInstance.CheckHealth()
            assert (MockGet.call_args[0][0] == "Characters/Rules/DataStore")

            await ClientInstance.FetchRulesDataStore()
            assert (MockGet.call_args[0][0] == "Characters/Rules/DataStore")

            await ClientInstance.FetchClassRules()
            assert (MockGet.call_args[0][0] == "Characters/Rules/Classes")

            MockResponse.json.return_value = []
            await ClientInstance.FetchCantripsList()
            assert (MockGet.call_args[0][0] == "Characters/Rules/Cantrips")

            MockResponse.json.return_value = {}
            await ClientInstance.FetchEquipmentData()
            assert (MockGet.call_args[0][0] == "Characters/Rules/EquipmentData")

            MockResponse.json.return_value = []
            await ClientInstance.FetchAllCharacters()
            assert (MockGet.call_args[0][0] == "Characters")

            await ClientInstance.FetchCharacterActions("char-1")
            assert (MockGet.call_args[0][0] == "Characters/char-1/Actions")

            MockResponse.json.return_value = {}
            await ClientInstance.FetchServerSettings("guild-1")
            assert (MockGet.call_args[0][0] == "Servers/guild-1/Settings")

            await ClientInstance.FetchCombatEncounter("chan-1")
            assert (MockGet.call_args[0][0] == "Combat/Encounters/chan-1")

            await ClientInstance.FetchGlobalVariable("gvar-1")
            assert (MockGet.call_args[0][0] == "Variables/Global/gvar-1")

        with MockLibrary.patch.object(ClientInstance.HTTPClient, "post", return_value = MockResponse) as MockPost:
            await ClientInstance.CreateCharacterAction("char-1", {"Name": "Slash"})
            assert (MockPost.call_args[0][0] == "Characters/char-1/Actions")

            await ClientInstance.CreateOrUpdateCounter("char-1", {"Name": "Ki"})
            assert (MockPost.call_args[0][0] == "Characters/char-1/Counters")

            await ClientInstance.SetCharacterVariables("char-1", {"foo": "bar"})
            assert (MockPost.call_args[0][0] == "Characters/char-1/Variables")

            await ClientInstance.ValidateAutomationTree([])
            assert (MockPost.call_args[0][0] == "Automations/Validate")

            await ClientInstance.CreateAlias({"Name": "test"})
            assert (MockPost.call_args[0][0] == "Aliases")

            await ClientInstance.CreateSnippet({"Name": "snip"})
            assert (MockPost.call_args[0][0] == "Snippets")

            await ClientInstance.SaveUserVariable("user-1", "hp", 10)
            assert (MockPost.call_args[0][0] == "Variables/User/user-1")

            await ClientInstance.SaveServerVariable("guild-1", "svar", "x")
            assert (MockPost.call_args[0][0] == "Variables/Server/guild-1")

            MockResponse.json.return_value = {"ID": "gvar-1"}
            await ClientInstance.CreateGlobalVariable("content", Name = "test")
            assert (MockPost.call_args[0][0] == "Variables/Global")

            MockResponse.json.return_value = {"Name": "Hero"}
            await ClientInstance.ImportCharacter("https://ddb.ac/characters/1", "12345")
            assert (MockPost.call_args[0][0] == "Characters/Import")

        MockResponse.json.return_value = {}
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "patch", return_value = MockResponse) as MockPatch:
            await ClientInstance.UpdateCharacterAction("char-1", "act-1", {"Name": "Bash"})
            assert (MockPatch.call_args[0][0] == "Characters/char-1/Actions/act-1")

            await ClientInstance.MutateCounter("char-1", "Ki", Delta = -1)
            assert (MockPatch.call_args[0][0] == "Characters/char-1/Counters/Ki")

            await ClientInstance.UpdateAlias("alias-1", {"Code": "1d20"})
            assert (MockPatch.call_args[0][0] == "Aliases/alias-1")

            await ClientInstance.UpdateSnippet("snip-1", {"Code": "-b 1d4"})
            assert (MockPatch.call_args[0][0] == "Snippets/snip-1")

        with MockLibrary.patch.object(ClientInstance.HTTPClient, "put", return_value = MockResponse) as MockPut:
            await ClientInstance.SaveServerSettings("guild-1", {"CommandPrefixDND5E": "!"})
            assert (MockPut.call_args[0][0] == "Servers/guild-1/Settings")

            await ClientInstance.SaveCombatEncounter("chan-1", {"RoundNumber": 1})
            assert (MockPut.call_args[0][0] == "Combat/Encounters/chan-1")

        MockResponse.json.return_value = {"IsSuccess": True}
        with MockLibrary.patch.object(ClientInstance.HTTPClient, "delete", return_value = MockResponse) as MockDelete:
            await ClientInstance.DeleteCharacterAction("char-1", "act-1")
            assert (MockDelete.call_args[0][0] == "Characters/char-1/Actions/act-1")

            await ClientInstance.DeleteCombatEncounter("chan-1")
            assert (MockDelete.call_args[0][0] == "Combat/Encounters/chan-1")

            await ClientInstance.DeleteAlias("alias-1")
            assert (MockDelete.call_args[0][0] == "Aliases/alias-1")

            await ClientInstance.DeleteSnippet("snip-1")
            assert (MockDelete.call_args[0][0] == "Snippets/snip-1")

        await ClientInstance.Close()
