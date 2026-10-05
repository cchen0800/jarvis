"""Write Tapper.xcodeproj beside this file's copy: a host app with nothing in
it and one UI test (Taps), the only way to tap in the simulator from a
script. The project file is made here, so no Xcode file is kept in the repo.

    python3 project.py <folder holding Host/ and Taps/>
"""
import sys
from pathlib import Path

out = Path(sys.argv[1])
ids: dict[str, str] = {}


def i(name: str) -> str:
    ids.setdefault(name, "B1%022X" % (len(ids) + 1))
    return ids[name]


def config(name: str, settings: dict) -> str:
    body = "".join(f"\t\t\t\t{k} = {v};\n" for k, v in settings.items())
    return (f"\t\t{i(name)} = {{\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {{\n{body}\t\t\t}};\n"
            f"\t\t\tname = {name.split('.')[-1]};\n\t\t}};\n")


def config_list(name: str, a: str, b: str) -> str:
    return (f"\t\t{i(name)} = {{\n\t\t\tisa = XCConfigurationList;\n\t\t\tbuildConfigurations = (\n\t\t\t\t{i(a)},\n\t\t\t\t{i(b)},\n\t\t\t);\n"
            "\t\t\tdefaultConfigurationIsVisible = 0;\n\t\t\tdefaultConfigurationName = Debug;\n\t\t};\n")


def phase(name: str, kind: str) -> str:
    return (f"\t\t{i(name)} = {{\n\t\t\tisa = {kind};\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n"
            "\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t};\n")


def target(name: str, kind: str, needs: str) -> str:
    return (f"\t\t{i('t.' + name)} = {{\n\t\t\tisa = PBXNativeTarget;\n\t\t\tbuildConfigurationList = {i('l.' + name)};\n"
            f"\t\t\tbuildPhases = (\n\t\t\t\t{i('s.' + name)},\n\t\t\t\t{i('f.' + name)},\n\t\t\t\t{i('r.' + name)},\n\t\t\t);\n"
            f"\t\t\tbuildRules = (\n\t\t\t);\n\t\t\tdependencies = (\n{needs}\t\t\t);\n"
            f"\t\t\tfileSystemSynchronizedGroups = (\n\t\t\t\t{i('g.' + name)},\n\t\t\t);\n\t\t\tname = {name};\n\t\t\tproductName = {name};\n"
            f"\t\t\tproductReference = {i('p.' + name)};\n\t\t\tproductType = \"{kind}\";\n\t\t}};\n")


common = {"CODE_SIGN_STYLE": "Automatic", "CURRENT_PROJECT_VERSION": "1", "GENERATE_INFOPLIST_FILE": "YES",
          "MARKETING_VERSION": "1.0", "PRODUCT_NAME": '"$(TARGET_NAME)"', "SWIFT_VERSION": "5.0", "TARGETED_DEVICE_FAMILY": "1"}
host = dict(common, PRODUCT_BUNDLE_IDENTIFIER="com.chris.jarvis.tapper.host",
            INFOPLIST_KEY_UIApplicationSceneManifest_Generation="YES", INFOPLIST_KEY_UILaunchScreen_Generation="YES")
taps = dict(common, PRODUCT_BUNDLE_IDENTIFIER="com.chris.jarvis.tapper.taps", TEST_TARGET_NAME="Host")
whole = {"ALWAYS_SEARCH_USER_PATHS": "NO", "CLANG_ENABLE_MODULES": "YES", "IPHONEOS_DEPLOYMENT_TARGET": "18.0", "SDKROOT": "iphoneos",
         "ONLY_ACTIVE_ARCH": "YES", "SWIFT_OPTIMIZATION_LEVEL": '"-Onone"', "ENABLE_TESTABILITY": "YES", "DEBUG_INFORMATION_FORMAT": "dwarf"}

o = "// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 77;\n\tobjects = {\n"
o += (f"\t\t{i('proxy')} = {{\n\t\t\tisa = PBXContainerItemProxy;\n\t\t\tcontainerPortal = {i('project')};\n\t\t\tproxyType = 1;\n"
      f"\t\t\tremoteGlobalIDString = {i('t.Host')};\n\t\t\tremoteInfo = Host;\n\t\t}};\n")
o += f"\t\t{i('p.Host')} = {{isa = PBXFileReference; explicitFileType = wrapper.application; includeInIndex = 0; path = Host.app; sourceTree = BUILT_PRODUCTS_DIR; }};\n"
o += f"\t\t{i('p.Taps')} = {{isa = PBXFileReference; explicitFileType = wrapper.cfbundle; includeInIndex = 0; path = Taps.xctest; sourceTree = BUILT_PRODUCTS_DIR; }};\n"
for name in ("Host", "Taps"):
    o += f"\t\t{i('g.' + name)} = {{isa = PBXFileSystemSynchronizedRootGroup; path = {name}; sourceTree = \"<group>\"; }};\n"
    o += phase("s." + name, "PBXSourcesBuildPhase") + phase("f." + name, "PBXFrameworksBuildPhase") + phase("r." + name, "PBXResourcesBuildPhase")
o += (f"\t\t{i('main')} = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n\t\t\t\t{i('g.Host')},\n\t\t\t\t{i('g.Taps')},\n\t\t\t\t{i('products')},\n\t\t\t);\n"
      "\t\t\tsourceTree = \"<group>\";\n\t\t};\n")
o += (f"\t\t{i('products')} = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n\t\t\t\t{i('p.Host')},\n\t\t\t\t{i('p.Taps')},\n\t\t\t);\n"
      "\t\t\tname = Products;\n\t\t\tsourceTree = \"<group>\";\n\t\t};\n")
o += target("Host", "com.apple.product-type.application", "")
o += target("Taps", "com.apple.product-type.bundle.ui-testing", f"\t\t\t\t{i('dep')},\n")
o += f"\t\t{i('dep')} = {{\n\t\t\tisa = PBXTargetDependency;\n\t\t\ttarget = {i('t.Host')};\n\t\t\ttargetProxy = {i('proxy')};\n\t\t}};\n"
o += (f"\t\t{i('project')} = {{\n\t\t\tisa = PBXProject;\n\t\t\tattributes = {{\n\t\t\t\tBuildIndependentTargetsInParallel = 1;\n"
      "\t\t\t\tLastSwiftUpdateCheck = 2700;\n\t\t\t\tLastUpgradeCheck = 2700;\n"
      f"\t\t\t\tTargetAttributes = {{\n\t\t\t\t\t{i('t.Taps')} = {{\n\t\t\t\t\t\tTestTargetID = {i('t.Host')};\n\t\t\t\t\t}};\n\t\t\t\t}};\n\t\t\t}};\n"
      f"\t\t\tbuildConfigurationList = {i('l.project')};\n\t\t\tdevelopmentRegion = en;\n\t\t\thasScannedForEncodings = 0;\n"
      f"\t\t\tknownRegions = (\n\t\t\t\ten,\n\t\t\t\tBase,\n\t\t\t);\n\t\t\tmainGroup = {i('main')};\n\t\t\tminimizedProjectReferenceProxies = 1;\n"
      f"\t\t\tpreferredProjectObjectVersion = 77;\n\t\t\tproductRefGroup = {i('products')};\n\t\t\tprojectDirPath = \"\";\n\t\t\tprojectRoot = \"\";\n"
      f"\t\t\ttargets = (\n\t\t\t\t{i('t.Host')},\n\t\t\t\t{i('t.Taps')},\n\t\t\t);\n\t\t}};\n")
o += config("project.Debug", whole) + config("project.Release", whole) + config("Host.Debug", host) + config("Host.Release", host)
o += config("Taps.Debug", taps) + config("Taps.Release", taps)
o += config_list("l.project", "project.Debug", "project.Release") + config_list("l.Host", "Host.Debug", "Host.Release")
o += config_list("l.Taps", "Taps.Debug", "Taps.Release")
o += f"\t}};\n\trootObject = {i('project')};\n}}\n"


def ref(name: str, product: str) -> str:
    return (f'<BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{i("t." + name)}" BuildableName="{product}" '
            f'BlueprintName="{name}" ReferencedContainer="container:Tapper.xcodeproj"></BuildableReference>')


scheme = f"""<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="2700" version="1.7">
  <BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES">
    <BuildActionEntries>
      <BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="NO" buildForArchiving="NO" buildForAnalyzing="NO">{ref("Host", "Host.app")}</BuildActionEntry>
      <BuildActionEntry buildForTesting="YES" buildForRunning="NO" buildForProfiling="NO" buildForArchiving="NO" buildForAnalyzing="NO">{ref("Taps", "Taps.xctest")}</BuildActionEntry>
    </BuildActionEntries>
  </BuildAction>
  <TestAction buildConfiguration="Debug" selectedDebuggerIdentifier="" selectedLauncherIdentifier="Xcode.IDEFoundation.Launcher.PosixSpawn" shouldUseLaunchSchemeArgsEnv="YES">
    <Testables><TestableReference skipped="NO">{ref("Taps", "Taps.xctest")}</TestableReference></Testables>
  </TestAction>
</Scheme>
"""
(out / "Tapper.xcodeproj" / "xcshareddata" / "xcschemes").mkdir(parents=True, exist_ok=True)
(out / "Tapper.xcodeproj" / "project.pbxproj").write_text(o)
(out / "Tapper.xcodeproj" / "xcshareddata" / "xcschemes" / "Taps.xcscheme").write_text(scheme)
