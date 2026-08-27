"""Generate an unsigned .shortcut plist for 'Ask Claude'."""
import plistlib, sys, uuid

URL, TOKEN = sys.argv[1], sys.argv[2]
OUT = sys.argv[3]

ASK = str(uuid.UUID(int=0xA51)).upper()
NET = str(uuid.UUID(int=0xB52)).upper()
KEY = str(uuid.UUID(int=0xC53)).upper()

def token_string(text, attachments=None):
    """Serialized text; attachments map '{pos, 1}' -> action output."""
    value = {"string": text}
    if attachments:
        value["attachmentsByRange"] = attachments
    return {"Value": value, "WFSerializationType": "WFTextTokenString"}

def output_ref(uuid_, name):
    return {"Type": "ActionOutput", "OutputUUID": uuid_, "OutputName": name}

OBJ = "￼"   # placeholder that an attachment replaces

actions = [
    {   # 1. Ask the user (Siri speaks the prompt, then listens)
        "WFWorkflowActionIdentifier": "is.workflow.actions.ask",
        "WFWorkflowActionParameters": {
            "UUID": ASK,
            "WFAskActionPrompt": "What do you want to ask Claude?",
            "WFInputType": "Text",
        },
    },
    {   # 2. POST it to the Mac Mini
        "WFWorkflowActionIdentifier": "is.workflow.actions.downloadurl",
        "WFWorkflowActionParameters": {
            "UUID": NET,
            "WFURL": URL,
            "WFHTTPMethod": "POST",
            "WFHTTPBodyType": "Json",
            "WFHTTPHeaders": {
                "Value": {"WFDictionaryFieldValueItems": [{
                    "WFItemType": 0,
                    "WFKey": token_string("Authorization"),
                    "WFValue": token_string(f"Bearer {TOKEN}"),
                }]},
                "WFSerializationType": "WFDictionaryFieldValue",
            },
            "WFJSONValues": {
                "Value": {"WFDictionaryFieldValueItems": [
                    {   # text = whatever was dictated
                        "WFItemType": 0,
                        "WFKey": token_string("text"),
                        "WFValue": token_string(
                            OBJ,
                            {"{0, 1}": output_ref(ASK, "Provided Input")}),
                    },
                    {   # speak=false: let Siri read the reply on whichever
                        # device you asked from, instead of the Mini's TTS
                        "WFItemType": 4,
                        "WFKey": token_string("speak"),
                        "WFValue": False,
                    },
                ]},
                "WFSerializationType": "WFDictionaryFieldValue",
            },
        },
    },
    {   # 3. Pull the answer out of the JSON
        "WFWorkflowActionIdentifier": "is.workflow.actions.getvalueforkey",
        "WFWorkflowActionParameters": {
            "UUID": KEY,
            "WFDictionaryKey": token_string("answer"),
            "WFInput": {
                "Value": output_ref(NET, "Contents of URL"),
                "WFSerializationType": "WFTextTokenAttachment",
            },
        },
    },
    {   # 4. Speak it back
        "WFWorkflowActionIdentifier": "is.workflow.actions.showresult",
        "WFWorkflowActionParameters": {
            "Text": token_string(OBJ, {"{0, 1}": output_ref(KEY, "Dictionary Value")}),
        },
    },
]

shortcut = {
    "WFWorkflowActions": actions,
    "WFWorkflowClientVersion": "2605.0.5",
    "WFWorkflowMinimumClientVersion": 900,
    "WFWorkflowMinimumClientVersionString": "900",
    "WFWorkflowHasOutputFallback": False,
    "WFWorkflowHasShortcutInputVariables": False,
    "WFWorkflowIcon": {
        "WFWorkflowIconStartColor": 946986751,
        "WFWorkflowIconGlyphNumber": 61440,
    },
    "WFWorkflowImportQuestions": [],
    "WFWorkflowInputContentItemClasses": ["WFStringContentItem"],
    "WFWorkflowTypes": ["NCWidget", "WatchKit"],
    "WFQuickActionSurfaces": [],
}

with open(OUT, "wb") as fh:
    plistlib.dump(shortcut, fh)
print("wrote", OUT)
