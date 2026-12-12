#!/usr/bin/env python3
"""Regenerates LaserNotes.xcodeproj from the files on disk. Run after adding/removing a source file; never hand-edit the pbxproj.

Targets:
  LaserNotes       iOS app            sources: LaserNotes/*.swift + Shared/*.swift, resources: LaserNotes/Assets.xcassets
  LaserNotesWidget  widget extension sources: LaserNotesWidget/*.swift + Shared/*.swift, Info.plist: LaserNotesWidget/Info.plist
Shared/ is compiled into both targets (Solarized palette + note model/store). No packages, no Xcode needed.
"""
import hashlib, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP, EXT = "LaserNotes", "LaserNotesWidget"
APP_BUNDLE, EXT_BUNDLE = "org.gbre.lasernotes", "org.gbre.lasernotes.widget"
APP_PROFILE, EXT_PROFILE = "LaserNotes App Store", "LaserNotes Widget App Store"


def uid(s):
    return hashlib.md5(s.encode()).hexdigest()[:24].upper()


def swift_in(d):
    return sorted(f for f in os.listdir(os.path.join(ROOT, d)) if f.endswith(".swift"))


app_src = [(APP, f) for f in swift_in(APP)] + [("Shared", f) for f in swift_in("Shared")]
ext_src = [(EXT, f) for f in swift_in(EXT)] + [("Shared", f) for f in swift_in("Shared")]
all_files = {(d, f) for d, f in app_src + ext_src}


def fref(d, f): return uid(f"fr/{d}/{f}")
def bfid(t, d, f): return uid(f"bf/{t}/{d}/{f}")


I = dict(project=uid("project"), main=uid("main"), prods=uid("products"),
         g_app=uid("g_app"), g_shared=uid("g_shared"), g_ext=uid("g_ext"),
         app_prod=uid("app_prod"), ext_prod=uid("ext_prod"),
         assets=uid("assets"), assets_b=uid("assets_b"), plist=uid("ext_plist"),
         ent_app=uid("ent_app"), ent_ext=uid("ent_ext"),
         t_app=uid("t_app"), t_ext=uid("t_ext"),
         app_src=uid("app_srcphase"), app_fw=uid("app_fw"), app_res=uid("app_res"), app_embed=uid("app_embed"),
         ext_src=uid("ext_srcphase"), ext_fw=uid("ext_fw"),
         embed_bf=uid("embed_bf"), dep=uid("dep"), proxy=uid("proxy"),
         cl_p=uid("cl_p"), cl_a=uid("cl_a"), cl_e=uid("cl_e"),
         dbg_p=uid("dbg_p"), rel_p=uid("rel_p"), dbg_a=uid("dbg_a"), rel_a=uid("rel_a"), dbg_e=uid("dbg_e"), rel_e=uid("rel_e"))

L = []
a = L.append
a("// !$*UTF8*$!\n{\n\tarchiveVersion = 1;\n\tclasses = {\n\t};\n\tobjectVersion = 56;\n\tobjects = {\n")

a("/* Begin PBXBuildFile section */")
for d, f in app_src: a(f"\t\t{bfid('app', d, f)} /* {f} in Sources */ = {{isa = PBXBuildFile; fileRef = {fref(d, f)} /* {f} */; }};")
for d, f in ext_src: a(f"\t\t{bfid('ext', d, f)} /* {f} in Sources */ = {{isa = PBXBuildFile; fileRef = {fref(d, f)} /* {f} */; }};")
a(f"\t\t{I['assets_b']} /* Assets.xcassets in Resources */ = {{isa = PBXBuildFile; fileRef = {I['assets']} /* Assets.xcassets */; }};")
a(f"\t\t{I['embed_bf']} /* {EXT}.appex in Embed Foundation Extensions */ = {{isa = PBXBuildFile; fileRef = {I['ext_prod']} /* {EXT}.appex */; settings = {{ATTRIBUTES = (RemoveHeadersOnCopy, ); }}; }};")
a("/* End PBXBuildFile section */\n")

a(f"/* Begin PBXContainerItemProxy section */\n\t\t{I['proxy']} /* PBXContainerItemProxy */ = {{\n\t\t\tisa = PBXContainerItemProxy;\n\t\t\tcontainerPortal = {I['project']} /* Project object */;\n\t\t\tproxyType = 1;\n\t\t\tremoteGlobalIDString = {I['t_ext']};\n\t\t\tremoteInfo = {EXT};\n\t\t}};\n/* End PBXContainerItemProxy section */\n")

a(f"/* Begin PBXCopyFilesBuildPhase section */\n\t\t{I['app_embed']} /* Embed Foundation Extensions */ = {{\n\t\t\tisa = PBXCopyFilesBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tdstPath = \"\";\n\t\t\tdstSubfolderSpec = 13;\n\t\t\tfiles = (\n\t\t\t\t{I['embed_bf']} /* {EXT}.appex in Embed Foundation Extensions */,\n\t\t\t);\n\t\t\tname = \"Embed Foundation Extensions\";\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n/* End PBXCopyFilesBuildPhase section */\n")

a("/* Begin PBXFileReference section */")
for d, f in sorted(all_files): a(f"\t\t{fref(d, f)} /* {f} */ = {{isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = {f}; sourceTree = \"<group>\"; }};")
a(f"\t\t{I['assets']} /* Assets.xcassets */ = {{isa = PBXFileReference; lastKnownFileType = folder.assetcatalog; path = Assets.xcassets; sourceTree = \"<group>\"; }};")
a(f"\t\t{I['plist']} /* Info.plist */ = {{isa = PBXFileReference; lastKnownFileType = text.plist.xml; path = Info.plist; sourceTree = \"<group>\"; }};")
a(f"\t\t{I['app_prod']} /* {APP}.app */ = {{isa = PBXFileReference; explicitFileType = wrapper.application; includeInIndex = 0; path = {APP}.app; sourceTree = BUILT_PRODUCTS_DIR; }};")
a(f"\t\t{I['ext_prod']} /* {EXT}.appex */ = {{isa = PBXFileReference; explicitFileType = \"wrapper.app-extension\"; includeInIndex = 0; path = {EXT}.appex; sourceTree = BUILT_PRODUCTS_DIR; }};")
a("/* End PBXFileReference section */\n")

a("/* Begin PBXFrameworksBuildPhase section */")
for k in ("app_fw", "ext_fw"):
    a(f"\t\t{I[k]} /* Frameworks */ = {{\n\t\t\tisa = PBXFrameworksBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};")
a("/* End PBXFrameworksBuildPhase section */\n")


def group(gid, name, path, kids):
    body = ",\n".join(f"\t\t\t\t{k} /* {n} */" for k, n in kids)
    return f"\t\t{gid} /* {name} */ = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n{body},\n\t\t\t);\n\t\t\tpath = {path};\n\t\t\tsourceTree = \"<group>\";\n\t\t}};"


a("/* Begin PBXGroup section */")
a(f"\t\t{I['main']} = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n\t\t\t\t{I['g_app']} /* {APP} */,\n\t\t\t\t{I['g_shared']} /* Shared */,\n\t\t\t\t{I['g_ext']} /* {EXT} */,\n\t\t\t\t{I['prods']} /* Products */,\n\t\t\t);\n\t\t\tsourceTree = \"<group>\";\n\t\t}};")
a(group(I['g_app'], APP, APP, [(fref(d, f), f) for d, f in sorted(all_files) if d == APP] + [(I['assets'], "Assets.xcassets")]))
a(group(I['g_shared'], "Shared", "Shared", [(fref(d, f), f) for d, f in sorted(all_files) if d == "Shared"]))
a(group(I['g_ext'], EXT, EXT, [(fref(d, f), f) for d, f in sorted(all_files) if d == EXT] + [(I['plist'], "Info.plist")]))
a(f"\t\t{I['prods']} /* Products */ = {{\n\t\t\tisa = PBXGroup;\n\t\t\tchildren = (\n\t\t\t\t{I['app_prod']} /* {APP}.app */,\n\t\t\t\t{I['ext_prod']} /* {EXT}.appex */,\n\t\t\t);\n\t\t\tname = Products;\n\t\t\tsourceTree = \"<group>\";\n\t\t}};\n/* End PBXGroup section */\n")

a("/* Begin PBXNativeTarget section */")
a(f"\t\t{I['t_app']} /* {APP} */ = {{\n\t\t\tisa = PBXNativeTarget;\n\t\t\tbuildConfigurationList = {I['cl_a']};\n\t\t\tbuildPhases = (\n\t\t\t\t{I['app_src']} /* Sources */,\n\t\t\t\t{I['app_fw']} /* Frameworks */,\n\t\t\t\t{I['app_res']} /* Resources */,\n\t\t\t\t{I['app_embed']} /* Embed Foundation Extensions */,\n\t\t\t);\n\t\t\tbuildRules = (\n\t\t\t);\n\t\t\tdependencies = (\n\t\t\t\t{I['dep']} /* PBXTargetDependency */,\n\t\t\t);\n\t\t\tname = {APP};\n\t\t\tproductName = {APP};\n\t\t\tproductReference = {I['app_prod']} /* {APP}.app */;\n\t\t\tproductType = \"com.apple.product-type.application\";\n\t\t}};")
a(f"\t\t{I['t_ext']} /* {EXT} */ = {{\n\t\t\tisa = PBXNativeTarget;\n\t\t\tbuildConfigurationList = {I['cl_e']};\n\t\t\tbuildPhases = (\n\t\t\t\t{I['ext_src']} /* Sources */,\n\t\t\t\t{I['ext_fw']} /* Frameworks */,\n\t\t\t);\n\t\t\tbuildRules = (\n\t\t\t);\n\t\t\tdependencies = (\n\t\t\t);\n\t\t\tname = {EXT};\n\t\t\tproductName = {EXT};\n\t\t\tproductReference = {I['ext_prod']} /* {EXT}.appex */;\n\t\t\tproductType = \"com.apple.product-type.app-extension\";\n\t\t}};")
a("/* End PBXNativeTarget section */\n")

a(f"/* Begin PBXProject section */\n\t\t{I['project']} /* Project object */ = {{\n\t\t\tisa = PBXProject;\n\t\t\tattributes = {{\n\t\t\t\tBuildIndependentTargetsInParallel = 1;\n\t\t\t\tLastSwiftUpdateCheck = 1500;\n\t\t\t\tLastUpgradeCheck = 1500;\n\t\t\t}};\n\t\t\tbuildConfigurationList = {I['cl_p']};\n\t\t\tcompatibilityVersion = \"Xcode 14.0\";\n\t\t\tdevelopmentRegion = en;\n\t\t\thasScannedForEncodings = 0;\n\t\t\tknownRegions = (\n\t\t\t\ten,\n\t\t\t\tBase,\n\t\t\t);\n\t\t\tmainGroup = {I['main']};\n\t\t\tproductRefGroup = {I['prods']} /* Products */;\n\t\t\tprojectDirPath = \"\";\n\t\t\tprojectRoot = \"\";\n\t\t\ttargets = (\n\t\t\t\t{I['t_app']} /* {APP} */,\n\t\t\t\t{I['t_ext']} /* {EXT} */,\n\t\t\t);\n\t\t}};\n/* End PBXProject section */\n")

a(f"/* Begin PBXResourcesBuildPhase section */\n\t\t{I['app_res']} /* Resources */ = {{\n\t\t\tisa = PBXResourcesBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n\t\t\t\t{I['assets_b']} /* Assets.xcassets in Resources */,\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};\n/* End PBXResourcesBuildPhase section */\n")

a("/* Begin PBXSourcesBuildPhase section */")
for key, tag, src in (("app_src", "app", app_src), ("ext_src", "ext", ext_src)):
    files = ",\n".join(f"\t\t\t\t{bfid(tag, d, f)} /* {f} in Sources */" for d, f in src)
    a(f"\t\t{I[key]} /* Sources */ = {{\n\t\t\tisa = PBXSourcesBuildPhase;\n\t\t\tbuildActionMask = 2147483647;\n\t\t\tfiles = (\n{files},\n\t\t\t);\n\t\t\trunOnlyForDeploymentPostprocessing = 0;\n\t\t}};")
a("/* End PBXSourcesBuildPhase section */\n")

a(f"/* Begin PBXTargetDependency section */\n\t\t{I['dep']} /* PBXTargetDependency */ = {{\n\t\t\tisa = PBXTargetDependency;\n\t\t\ttarget = {I['t_ext']} /* {EXT} */;\n\t\t\ttargetProxy = {I['proxy']} /* PBXContainerItemProxy */;\n\t\t}};\n/* End PBXTargetDependency section */\n")

common = ("ALWAYS_SEARCH_USER_PATHS = NO; CLANG_ENABLE_MODULES = YES; CLANG_ENABLE_OBJC_ARC = YES; ENABLE_USER_SCRIPT_SANDBOXING = YES; "
          "GCC_C_LANGUAGE_STANDARD = gnu17; IPHONEOS_DEPLOYMENT_TARGET = 17.0; SDKROOT = iphoneos; SWIFT_VERSION = 5.0; MTL_FAST_MATH = YES;")
dbg = common + " DEBUG_INFORMATION_FORMAT = dwarf; ENABLE_TESTABILITY = YES; GCC_OPTIMIZATION_LEVEL = 0; ONLY_ACTIVE_ARCH = YES; SWIFT_OPTIMIZATION_LEVEL = \"-Onone\"; SWIFT_ACTIVE_COMPILATION_CONDITIONS = DEBUG;"
rel = common + " DEBUG_INFORMATION_FORMAT = \"dwarf-with-dsym\"; ENABLE_NS_ASSERTIONS = NO; SWIFT_COMPILATION_MODE = wholemodule; VALIDATE_PRODUCT = YES;"
tgt_common = ("CODE_SIGN_STYLE = Manual; CURRENT_PROJECT_VERSION = 1; MARKETING_VERSION = 1.0; GENERATE_INFOPLIST_FILE = YES; "
              "INFOPLIST_KEY_ITSAppUsesNonExemptEncryption = NO; "
              "LD_RUNPATH_SEARCH_PATHS = \"$(inherited) @executable_path/Frameworks\"; PRODUCT_NAME = \"$(TARGET_NAME)\"; "
              "SUPPORTS_MACCATALYST = NO; SUPPORTED_PLATFORMS = \"iphoneos iphonesimulator\"; SWIFT_EMIT_LOC_STRINGS = YES; TARGETED_DEVICE_FAMILY = 1;")
app_t = (tgt_common + f" ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME = AccentColor; "
         f"INFOPLIST_KEY_CFBundleDisplayName = \"LaserNotes\"; "
         "INFOPLIST_FILE = LaserNotes/Info.plist; INFOPLIST_KEY_UILaunchScreen_Generation = YES; INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone = \"UIInterfaceOrientationPortrait\"; "
         "INFOPLIST_KEY_UIUserInterfaceStyle = Automatic; "
         f"CODE_SIGN_ENTITLEMENTS = {APP}/{APP}.entitlements; PRODUCT_BUNDLE_IDENTIFIER = {APP_BUNDLE};")
ext_t = (tgt_common.replace("GENERATE_INFOPLIST_FILE = YES;", "GENERATE_INFOPLIST_FILE = NO;") +
         f" INFOPLIST_FILE = {EXT}/Info.plist; "
         f"CODE_SIGN_ENTITLEMENTS = {EXT}/{EXT}.entitlements; PRODUCT_BUNDLE_IDENTIFIER = {EXT_BUNDLE}; SKIP_INSTALL = YES; APPLICATION_EXTENSION_API_ONLY = YES;")
# the specifier only bites in the signed (CI) archive; unsigned compile checks pass CODE_SIGNING_ALLOWED=NO
app_rel = app_t + f" PROVISIONING_PROFILE_SPECIFIER = \"{APP_PROFILE}\";"
ext_rel = ext_t + f" PROVISIONING_PROFILE_SPECIFIER = \"{EXT_PROFILE}\";"


def cfg(i, n, s):
    return f"\t\t{i} /* {n} */ = {{\n\t\t\tisa = XCBuildConfiguration;\n\t\t\tbuildSettings = {{\n" + "".join(f"\t\t\t\t{x.strip()};\n" for x in s.split(";") if x.strip()) + f"\t\t\t}};\n\t\t\tname = {n};\n\t\t}};"


a("/* Begin XCBuildConfiguration section */")
for i, n, s in ((I['dbg_p'], "Debug", dbg), (I['rel_p'], "Release", rel), (I['dbg_a'], "Debug", app_t), (I['rel_a'], "Release", app_rel),
                (I['dbg_e'], "Debug", ext_t), (I['rel_e'], "Release", ext_rel)):
    a(cfg(i, n, s))
a("/* End XCBuildConfiguration section */\n")

a("/* Begin XCConfigurationList section */")
for cl, d, r, what in ((I['cl_p'], I['dbg_p'], I['rel_p'], "PBXProject"), (I['cl_a'], I['dbg_a'], I['rel_a'], "PBXNativeTarget"), (I['cl_e'], I['dbg_e'], I['rel_e'], "PBXNativeTarget")):
    a(f"\t\t{cl} /* Build configuration list for {what} */ = {{\n\t\t\tisa = XCConfigurationList;\n\t\t\tbuildConfigurations = (\n\t\t\t\t{d} /* Debug */,\n\t\t\t\t{r} /* Release */,\n\t\t\t);\n\t\t\tdefaultConfigurationIsVisible = 0;\n\t\t\tdefaultConfigurationName = Release;\n\t\t}};")
a("/* End XCConfigurationList section */")
a(f"\t}};\n\trootObject = {I['project']} /* Project object */;\n}}\n")

proj = os.path.join(ROOT, f"{APP}.xcodeproj")
os.makedirs(os.path.join(proj, "xcshareddata/xcschemes"), exist_ok=True)
open(os.path.join(proj, "project.pbxproj"), "w").write("\n".join(L))
ref = f'BuildableIdentifier = "primary" BlueprintIdentifier = "{I["t_app"]}" BuildableName = "{APP}.app" BlueprintName = "{APP}" ReferencedContainer = "container:{APP}.xcodeproj"'
open(os.path.join(proj, f"xcshareddata/xcschemes/{APP}.xcscheme"), "w").write(f"""<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion = "1500" version = "1.7">
   <BuildAction parallelizeBuildables = "YES" buildImplicitDependencies = "YES">
      <BuildActionEntries>
         <BuildActionEntry buildForTesting = "YES" buildForRunning = "YES" buildForProfiling = "YES" buildForArchiving = "YES" buildForAnalyzing = "YES">
            <BuildableReference {ref}></BuildableReference>
         </BuildActionEntry>
      </BuildActionEntries>
   </BuildAction>
   <TestAction buildConfiguration = "Debug" selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB" shouldUseLaunchSchemeArgsEnv = "YES"></TestAction>
   <LaunchAction buildConfiguration = "Debug" selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle = "0" useCustomWorkingDirectory = "NO" ignoresPersistentStateOnLaunch = "NO" debugDocumentVersioning = "YES" debugServiceExtension = "internal" allowLocationSimulation = "YES">
      <BuildableProductRunnable runnableDebuggingMode = "0">
         <BuildableReference {ref}></BuildableReference>
      </BuildableProductRunnable>
   </LaunchAction>
   <ProfileAction buildConfiguration = "Release" shouldUseLaunchSchemeArgsEnv = "YES" savedToolIdentifier = "" useCustomWorkingDirectory = "NO" debugDocumentVersioning = "YES"></ProfileAction>
   <AnalyzeAction buildConfiguration = "Debug"></AnalyzeAction>
   <ArchiveAction buildConfiguration = "Release" revealArchiveInOrganizer = "YES"></ArchiveAction>
</Scheme>
""")
print("wrote", proj, len(app_src), "app sources,", len(ext_src), "extension sources")
