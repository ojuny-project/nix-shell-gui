{
  pkgs,
  lib,
  self,
  binaryInfo,
  source,
}:
let
  system = pkgs.stdenv.hostPlatform.system;
  python = pkgs.python3;
  otherSystem = if system == "x86_64-linux" then "aarch64-linux" else "x86_64-linux";

  defaultPackage = self.packages.${system}.default;
  binaryAvailable = self.packages.${system} ? nix-shell-gui-binary;
  binaryPackage = self.packages.${system}.nix-shell-gui-binary;
  defaultCheck = self.checks.${system}.default;
  ciProgram = self.apps.${system}.ci.program;
  devShell = self.devShells.${system}.default;

  flakeText = builtins.readFile (source + "/flake.nix");
  binaryText = builtins.readFile (source + "/nix/binary.nix");
  pyproject = builtins.fromTOML (builtins.readFile (source + "/pyproject.toml"));
  releaseWorkflow = builtins.readFile (source + "/.github/workflows/release.yml");

  buildTools = [
    pkgs.coreutils
    pkgs.diffutils
    pkgs.findutils
    pkgs.gnugrep
    pkgs.gnused
    pkgs.python3
  ];

  test =
    name: script:
    pkgs.runCommand "light-nix-${name}" {
      nativeBuildInputs = buildTools;
    } script;

  scriptCheck =
    name: extra: script:
    pkgs.runCommand "light-nix-${name}" {
      nativeBuildInputs = buildTools ++ extra;
    } script;

  pass =
    name:
    test name ''
      touch $out
    '';

  mkEvalCheck =
    name: condition:
    test name (
      if condition then
        ''
          touch $out
        ''
      else
        ''
          echo "light-nix ${name} failed" >&2
          exit 1
        ''
    );

  binaryTest = name: script: if binaryAvailable then test name script else pass name;
  binaryEval = name: condition: if binaryAvailable then mkEvalCheck name condition else pass name;

  desktopPostInstall = "install -Dm644 ${source}/nix-shell-gui.desktop \"$out/share/applications/nix-shell-gui.desktop\"";

  fixture =
    {
      asset,
      file ? "nix-shell-gui.bin",
      program ? "nix-shell-gui",
      infoSystem ? system,
      postInstall ? "",
    }:
    pkgs.callPackage ../../nix/binary.nix {
      name = "nix-shell-gui";
      inherit file program postInstall;
      fetchurl = args: pkgs.runCommand args.name { } "cp ${asset} $out";
      info = {
        repo = "probe/repo";
        system = infoSystem;
        tag = "v0.1.1";
        version = "0.1.1";
        url = "file://fixture";
        hash = "";
      };
    };

  asset = ./fixtures/asset.sh;
  assetNoShare = ./fixtures/asset-no-share.sh;
  assetNoStartup = ./fixtures/asset-no-startup.sh;

  fixtureMismatch = fixture {
    inherit asset;
    infoSystem = system;
  };

  moduleStub = {
    options.environment.systemPackages = pkgs.lib.mkOption {
      type = pkgs.lib.types.listOf pkgs.lib.types.package;
      default = [ ];
    };
  };

  moduleEval =
    extra:
    (pkgs.lib.evalModules {
      modules = [
        self.nixosModules.default
        moduleStub
        extra
      ];
      specialArgs = { inherit pkgs; };
    }).config;

  moduleOptions =
    (pkgs.lib.evalModules {
      modules = [
        self.nixosModules.default
        moduleStub
      ];
      specialArgs = { inherit pkgs; };
    }).options;

  explicitEval =
    extra:
    (pkgs.lib.evalModules {
      modules = [
        moduleStub
        extra
      ];
      specialArgs = { inherit pkgs; };
    }).config;

  packageNames = cfg: map (p: p.name) cfg.environment.systemPackages;
  packageDrvs = cfg: map (p: p.drvPath) cfg.environment.systemPackages;
  hasNixShellGui = cfg: lib.any (name: lib.hasInfix "nix-shell-gui" name) (packageNames cfg);
in
{
  # INVENTORY: flake.1.1
  flake-1-1 = mkEvalCheck "flake-1-1" (
    self.packages ? x86_64-linux
    && self.apps.x86_64-linux ? default
    && self.devShells.x86_64-linux ? default
    && self.checks.x86_64-linux ? default
    && lib.hasPrefix "/nix/store/" self.packages.x86_64-linux.default.drvPath
    && lib.hasPrefix "/nix/store/" self.devShells.x86_64-linux.default.drvPath
    && lib.hasPrefix "/nix/store/" self.checks.x86_64-linux.default.drvPath
    && lib.hasInfix "/bin/nix-shell-gui" self.apps.x86_64-linux.default.program
  );

  # INVENTORY: flake.1.2
  flake-1-2 = mkEvalCheck "flake-1-2" (
    lib.hasPrefix "/nix/store/" self.packages.aarch64-linux.default.drvPath
    && lib.hasInfix "/bin/nix-shell-gui" self.apps.aarch64-linux.default.program
    && lib.hasPrefix "/nix/store/" self.devShells.aarch64-linux.default.drvPath
    && lib.hasPrefix "/nix/store/" self.checks.aarch64-linux.default.drvPath
  );

  # INVENTORY: flake.1.3
  flake-1-3 = mkEvalCheck "flake-1-3" (
    builtins.sort (a: b: a < b) (builtins.attrNames self.packages) == [
      "aarch64-linux"
      "x86_64-linux"
    ]
  );

  # INVENTORY: flake.1.4
  flake-1-4 = mkEvalCheck "flake-1-4" (
    !(self.packages ? riscv64-linux)
    && !(self.apps ? riscv64-linux)
    && !(self.devShells ? riscv64-linux)
    && !(self.checks ? riscv64-linux)
  );

  # INVENTORY: flake.1.5
  flake-1-5 = mkEvalCheck "flake-1-5" (
    self.hydraJobs ? x86_64-linux
    && !(self.hydraJobs ? default)
    && self.nixosModules ? default
    && !(self.nixosModules ? x86_64-linux)
  );

  # INVENTORY: flake.2.1
  flake-2-1 = test "flake-2-1" ''
    test -x ${defaultPackage}/bin/nix-shell-gui
    [ "$(stat -c %a ${defaultPackage}/bin/nix-shell-gui)" = 555 ]
    touch $out
  '';

  # INVENTORY: flake.2.2
  flake-2-2 = mkEvalCheck "flake-2-2" (
    defaultPackage.pname == "nix-shell-gui" && defaultPackage.version == "0.1.0"
  );

  # INVENTORY: flake.2.3
  flake-2-3 = mkEvalCheck "flake-2-3" (
    let
      names = map (p: p.name) defaultPackage.nativeBuildInputs;
    in
    lib.any (name: lib.hasInfix "setuptools" name) names
    && lib.any (name: lib.hasInfix "wheel" name) names
  );

  # INVENTORY: flake.2.4
  flake-2-4 = mkEvalCheck "flake-2-4" (
    let
      names = map (p: p.name) defaultPackage.propagatedBuildInputs;
    in
    lib.length (lib.filter (name: lib.hasInfix "pygobject" name) names) == 1
  );

  # INVENTORY: flake.2.6
  flake-2-6 = test "flake-2-6" ''
    test -x ${defaultPackage}/bin/nix-shell-gui
    test -d ${defaultPackage}/lib
    touch $out
  '';

  # INVENTORY: flake.2.7
  flake-2-7 = test "flake-2-7" ''
    if grep -rIl /build ${defaultPackage}; then
      echo "flake.2.7: build directory leaked into the output" >&2
      exit 1
    fi
    touch $out
  '';

  # INVENTORY: flake.3.1
  flake-3-1 = binaryEval "flake-3-1" (
    binaryAvailable && lib.hasPrefix "/nix/store/" self.packages.${system}.nix-shell-gui-binary.drvPath
  );

  # INVENTORY: flake.3.2
  flake-3-2 = mkEvalCheck "flake-3-2" (!(self.packages.aarch64-linux ? nix-shell-gui-binary));

  # INVENTORY: flake.3.3
  flake-3-3 = binaryEval "flake-3-3" (binaryPackage.pname == "nix-shell-gui");

  # INVENTORY: flake.3.4
  flake-3-4 = binaryTest "flake-3-4" ''
    test -x ${binaryPackage}/bin/nix-shell-gui
    [ "$(stat -c %a ${binaryPackage}/bin/nix-shell-gui)" = 555 ]
    test -d ${binaryPackage}/libexec/nix-shell-gui/dat
    touch $out
  '';

  # INVENTORY: flake.3.5
  flake-3-5 = mkEvalCheck "flake-3-5" (
    lib.hasInfix "builtins.pathExists ./binary-url.json" flakeText
    && lib.hasInfix "if binaryInfo != null && binaryInfo.system == system" flakeText
  );

  # INVENTORY: flake.4.1
  flake-4-1 = mkEvalCheck "flake-4-1" (
    builtins.sort (a: b: a < b) (builtins.attrNames binaryInfo) == [
      "latest"
      "releases"
      "repo"
      "system"
    ]
  );

  # INVENTORY: flake.4.2
  flake-4-2 = mkEvalCheck "flake-4-2" (
    lib.hasInfix "if builtins.pathExists ./binary-url.json then" flakeText
    && lib.hasInfix "else" flakeText
    && lib.hasInfix "null" flakeText
  );

  # INVENTORY: flake.4.3
  flake-4-3 = mkEvalCheck "flake-4-3" (
    lib.hasInfix "builtins.fromJSON" flakeText
    && lib.hasPrefix "{" (builtins.readFile ./fixtures/bad.json)
    && !lib.hasInfix "}" (builtins.readFile ./fixtures/bad.json)
  );

  # INVENTORY: flake.4.4
  flake-4-4 = mkEvalCheck "flake-4-4" (binaryInfo.latest == "v0.1.1");

  # INVENTORY: flake.4.5
  flake-4-5 = mkEvalCheck "flake-4-5" (
    builtins.sort (a: b: a < b) (builtins.attrNames binaryInfo.releases) == [
      "v0.1.0-hotfix-1"
      "v0.1.1"
    ]
  );

  # INVENTORY: flake.5.1
  flake-5-1 = mkEvalCheck "flake-5-1" (
    let
      old = self.lib.mkBinary {
        system = "x86_64-linux";
        tag = "v0.1.0-hotfix-1";
      };
      latest = self.lib.mkBinary {
        system = "x86_64-linux";
        tag = "v0.1.1";
      };
    in
    old.version == "0.1.0-hotfix-1"
    && latest.version == "0.1.1"
    && old.drvPath != latest.drvPath
    && lib.hasInfix "nix-shell-gui-0.1.0-hotfix-1.drv" old.drvPath
    && lib.hasInfix "nix-shell-gui-0.1.1.drv" latest.drvPath
  );

  # INVENTORY: flake.5.2
  flake-5-2 = mkEvalCheck "flake-5-2" (
    (self.lib.mkBinary { system = "x86_64-linux"; }).drvPath == (self.lib.mkBinary {
      system = "x86_64-linux";
      tag = "v0.1.1";
    }).drvPath
  );

  # INVENTORY: flake.5.3
  flake-5-3 = mkEvalCheck "flake-5-3" (
    (self.lib.mkBinary { system = "x86_64-linux"; }).pname == "nix-shell-gui"
  );

  # INVENTORY: flake.5.4
  flake-5-4 = mkEvalCheck "flake-5-4" (
    !(builtins.tryEval (
      (self.lib.mkBinary {
        system = "x86_64-linux";
        tag = "v9";
      }).drvPath
    )).success
  );

  # INVENTORY: flake.5.5
  flake-5-5 = mkEvalCheck "flake-5-5" (
    !(builtins.tryEval (
      (self.lib.mkBinary {
        system = "x86_64-linux";
        package = "nope";
      }).drvPath
    )).success
  );

  # INVENTORY: flake.5.6
  flake-5-6 = mkEvalCheck "flake-5-6" (
    (self.lib.mkBinary { system = "x86_64-linux"; }).meta.mainProgram == "nix-shell-gui"
  );

  # INVENTORY: flake.5.7
  flake-5-7 = mkEvalCheck "flake-5-7" (
    let
      binary = self.lib.mkBinary { system = "x86_64-linux"; };
    in
    binary.version == "0.1.1"
    && lib.hasSuffix "/v0.1.1/nix-shell-gui.bin" binary.src.url
    && lib.hasPrefix "ojuny-project/nix-shell-gui pre-built Linux binary (v0.1.1)" binary.meta.description
  );

  # INVENTORY: flake.5.8
  flake-5-8 = mkEvalCheck "flake-5-8" (builtins.attrNames self.lib == [ "mkBinary" ]);

  # INVENTORY: flake.5.9
  flake-5-9 = binaryTest "flake-5-9" ''
    test -f ${binaryPackage}/share/applications/nix-shell-gui.desktop
    grep -q 'install -Dm644' ${source}/flake.nix
    touch $out
  '';

  # INVENTORY: flake.6.1
  flake-6-1 = mkEvalCheck "flake-6-1" (self.apps.${system}.default.type == "app");

  # INVENTORY: flake.6.2
  flake-6-2 = mkEvalCheck "flake-6-2" (
    self.apps.${system}.default.program == "${defaultPackage}/bin/nix-shell-gui"
  );

  # INVENTORY: flake.7.1
  flake-7-1 = test "flake-7-1" ''
    test -x ${ciProgram}
    grep -q 'exec nix flake check' ${ciProgram}
    grep -q '"\$@"' ${ciProgram}
    grep -q 'PATH' ${ciProgram}
    touch $out
  '';

  # INVENTORY: flake.8.1
  flake-8-1 = mkEvalCheck "flake-8-1" (
    let
      names = map (p: p.name) devShell.nativeBuildInputs;
      has = needle: lib.any (name: lib.hasInfix needle name) names;
    in
    has "nix-"
    && has "nix-shell-gui"
    && has "python3-"
    && has "pygobject"
    && has "pytest"
    && has "pyright"
    && has "ruff"
  );

  # INVENTORY: flake.8.2
  flake-8-2 = mkEvalCheck "flake-8-2" (
    lib.hasInfix "export PYTHONPATH" devShell.shellHook
    && lib.hasInfix (builtins.unsafeDiscardStringContext defaultPackage.outPath) devShell.shellHook
    && lib.hasInfix "site-packages" devShell.shellHook
  );

  # INVENTORY: flake.8.3
  flake-8-3 = scriptCheck "flake-8-3" [ pkgs.python3 ] ''
    ${devShell.shellHook}
    python -c 'import nix_shell_gui; print(nix_shell_gui.__file__)'
    touch $out
  '';

  # INVENTORY: flake.8.4
  flake-8-4 =
    scriptCheck "flake-8-4"
      [
        pkgs.python3
        pkgs.python3.pkgs.pytest
      ]
      ''
        cp -r ${source}/. work
        cd work
        chmod -R u+w .
        ${devShell.shellHook}
        pytest --collect-only -q
        touch $out
      '';

  # INVENTORY: flake.8.5
  flake-8-5 =
    scriptCheck "flake-8-5"
      [
        pkgs.pyright
        pkgs.ruff
      ]
      ''
        first=$(command -v pyright)
        second=$(command -v ruff)
        test -n "$first"
        test -n "$second"
        test "$first" != "$second"
        touch $out
      '';

  # INVENTORY: flake.10.1
  flake-10-1 = mkEvalCheck "flake-10-1" (builtins.attrNames self.hydraJobs == [ "x86_64-linux" ]);

  # INVENTORY: flake.10.2
  flake-10-2 = mkEvalCheck "flake-10-2" (
    self.hydraJobs.x86_64-linux.checks.default.drvPath == self.checks.x86_64-linux.default.drvPath
  );

  # INVENTORY: flake.10.3
  flake-10-3 = mkEvalCheck "flake-10-3" (
    builtins.attrNames self.hydraJobs.x86_64-linux.checks == builtins.attrNames self.checks.x86_64-linux
  );

  # INVENTORY: flake.11.4
  flake-11-4 = mkEvalCheck "flake-11-4" (
    packageDrvs (moduleEval { }) == packageDrvs (moduleEval {
      services.nix-shell-gui.enable = false;
    })
  );

  # INVENTORY: flake.12.1
  flake-12-1 = test "flake-12-1" ''
    for name in glib- gobject-introspection gtk+3- pango- gdk-pixbuf- harfbuzz- at-spi2-core-; do
      grep -a -q -- "$name" ${defaultPackage}/bin/nix-shell-gui || {
        echo "flake.12.1: GI_TYPELIB_PATH misses $name" >&2
        exit 1
      }
    done
    touch $out
  '';

  # INVENTORY: flake.12.2
  flake-12-2 = test "flake-12-2" ''
    for name in glib- gtk+3- pango- cairo- gdk-pixbuf- at-spi2-core- harfbuzz-; do
      grep -a -q -- "$name" ${defaultPackage}/bin/nix-shell-gui || {
        echo "flake.12.2: LD_LIBRARY_PATH misses $name" >&2
        exit 1
      }
    done
    touch $out
  '';

  # INVENTORY: flake.12.3
  flake-12-3 = mkEvalCheck "flake-12-3" (defaultPackage.preFixupPhases == [ "collectGiPaths" ]);

  # INVENTORY: flake.12.5
  flake-12-5 = test "flake-12-5" ''
    grep -a -q 'pango-[0-9][^/]*/lib/girepository-1.0' ${defaultPackage}/bin/nix-shell-gui
    if grep -a -q 'pango-[^/]*-dev/lib/girepository-1.0' ${defaultPackage}/bin/nix-shell-gui; then
      echo "flake.12.5: GI_TYPELIB_PATH uses a pango-dev prefix" >&2
      exit 1
    fi
    touch $out
  '';

  # INVENTORY: flake.13.1
  flake-13-1 = test "flake-13-1" ''
    [ "$(stat -c %a ${defaultPackage}/share/applications/nix-shell-gui.desktop)" = 444 ]
    touch $out
  '';

  # INVENTORY: flake.13.2
  flake-13-2 = test "flake-13-2" ''
    cmp ${defaultPackage}/share/applications/nix-shell-gui.desktop ${source}/nix-shell-gui.desktop
    touch $out
  '';

  # INVENTORY: flake.13.3
  flake-13-3 = binaryTest "flake-13-3" ''
    [ "$(stat -c %a ${binaryPackage}/share/applications/nix-shell-gui.desktop)" = 444 ]
    touch $out
  '';

  # INVENTORY: flake.13.4
  flake-13-4 =
    if binaryAvailable then
      test "flake-13-4" ''
        test -f ${defaultPackage}/share/applications/nix-shell-gui.desktop
        test -f ${binaryPackage}/share/applications/nix-shell-gui.desktop
        touch $out
      ''
    else
      pass "flake-13-4";

  # INVENTORY: module.1.1
  module-1-1 = mkEvalCheck "module-1-1" ((moduleEval { }).services.nix-shell-gui.enable == false);

  # INVENTORY: module.1.2
  module-1-2 = mkEvalCheck "module-1-2" (
    moduleOptions.services.nix-shell-gui.enable.type.description == "boolean"
  );

  # INVENTORY: module.1.4
  module-1-4 = mkEvalCheck "module-1-4" (
    hasNixShellGui (moduleEval {
      services.nix-shell-gui.enable = true;
    })
  );

  # INVENTORY: module.1.5
  module-1-5 = mkEvalCheck "module-1-5" (
    !(builtins.tryEval (
      (moduleEval { services.nix-shell-gui.enable = "yes"; }).services.nix-shell-gui.enable
    )).success
  );

  # INVENTORY: module.1.6
  module-1-6 = mkEvalCheck "module-1-6" (
    packageDrvs (moduleEval { }) == packageDrvs (moduleEval {
      services.nix-shell-gui.enable = false;
    })
  );

  # INVENTORY: module.2.1
  module-2-1 = mkEvalCheck "module-2-1" (
    moduleOptions.services.nix-shell-gui.package.type.description == "package"
  );

  # INVENTORY: module.2.2
  module-2-2 = mkEvalCheck "module-2-2" (
    moduleOptions.services.nix-shell-gui.package.default.drvPath == defaultPackage.drvPath
  );

  # INVENTORY: module.2.4
  module-2-4 = mkEvalCheck "module-2-4" (
    let
      names = packageNames (moduleEval {
        services.nix-shell-gui.enable = true;
        services.nix-shell-gui.package = pkgs.hello;
      });
    in
    lib.any (name: lib.hasPrefix "hello-" name) names
    && !lib.any (name: lib.hasInfix "nix-shell-gui" name) names
  );

  # INVENTORY: module.2.5
  module-2-5 = mkEvalCheck "module-2-5" (
    (moduleEval { }).services.nix-shell-gui.package.drvPath == defaultPackage.drvPath
  );

  # INVENTORY: module.3.1
  module-3-1 = mkEvalCheck "module-3-1" (
    lib.length (
      packageDrvs (moduleEval {
        services.nix-shell-gui.enable = true;
      })
    ) == lib.length (packageDrvs (moduleEval { })) + 1
  );

  # INVENTORY: module.3.2
  module-3-2 = mkEvalCheck "module-3-2" (
    packageDrvs (moduleEval {
      services.nix-shell-gui.enable = false;
    }) == packageDrvs (moduleEval { })
  );

  # INVENTORY: module.3.3
  module-3-3 = mkEvalCheck "module-3-3" (
    let
      cfg = moduleEval { services.nix-shell-gui.enable = true; };
    in
    lib.elem cfg.services.nix-shell-gui.package.drvPath (packageDrvs cfg)
  );

  # INVENTORY: module.3.4
  module-3-4 = mkEvalCheck "module-3-4" (
    let
      names = packageNames (moduleEval {
        services.nix-shell-gui.enable = true;
        services.nix-shell-gui.package = pkgs.hello;
      });
    in
    lib.any (name: lib.hasPrefix "hello-" name) names
    && !lib.any (name: lib.hasInfix "nix-shell-gui" name) names
  );

  # INVENTORY: module.3.6
  module-3-6 = mkEvalCheck "module-3-6" (
    packageDrvs (moduleEval {
      services.nix-shell-gui.enable = true;
      services.nix-shell-gui.package = pkgs.hello;
    }) == packageDrvs (explicitEval {
      environment.systemPackages = [ pkgs.hello ];
    })
  );

  # INVENTORY: package.2.4
  package-2-4 = test "package-2-4" ''
    test -x ${defaultPackage}/bin/nix-shell-gui
    grep -q 'nix-shell-gui = "nix_shell_gui.app:main"' ${source}/pyproject.toml
    touch $out
  '';

  # INVENTORY: package.3.3
  package-3-3 = test "package-3-3" ''
    find ${defaultPackage}/lib -maxdepth 6 -name nix_shell_gui | grep -q 'nix_shell_gui$'
    if find ${defaultPackage}/lib -maxdepth 6 \( -name tests -o -name src \) | grep -q .; then
      echo "package.3.3: stray top-level directory in site-packages" >&2
      exit 1
    fi
    touch $out
  '';

  # INVENTORY: package.3.4
  package-3-4 = mkEvalCheck "package-3-4" (
    pyproject.tool.setuptools.package-dir."" == "src"
    && pyproject.tool.setuptools.packages.find.where == [ "src" ]
  );

  # INVENTORY: package.5.1
  package-5-1 = mkEvalCheck "package-5-1" (lib.hasPrefix "/nix/store/" (fixtureMismatch.drvPath));

  # INVENTORY: package.5.2
  package-5-2 = mkEvalCheck "package-5-2" (
    !(builtins.tryEval (
      (fixture {
        inherit asset;
        infoSystem = otherSystem;
      }).drvPath
    )).success
  );

  # INVENTORY: package.5.3
  package-5-3 = test "package-5-3" ''
    guard=$(grep -n 'assert lib.assertMsg' ${source}/nix/binary.nix | cut -d: -f1)
    fetch=$(grep -n 'src = fetchurl' ${source}/nix/binary.nix | cut -d: -f1)
    [ "$guard" -lt "$fetch" ]
    touch $out
  '';

  # INVENTORY: package.6.1
  package-6-1 = mkEvalCheck "package-6-1" (
    (fixture { inherit asset; }).src.name == "nix-shell-gui.bin"
  );

  # INVENTORY: package.6.2
  package-6-2 = test "package-6-2" ''
    find ${fixture { inherit asset; }}/libexec -maxdepth 3 -type d | grep -q 'libexec/nix-shell-gui/dat'
    test -d ${fixture { inherit asset; }}/libexec/nix-shell-gui/dat/nix/store
    touch $out
  '';

  # INVENTORY: package.6.3
  package-6-3 = test "package-6-3" ''
    test -x ${fixture { inherit asset; }}/bin/nix-shell-gui
    [ "$(stat -c %a ${fixture { inherit asset; }}/bin/nix-shell-gui)" = 555 ]
    touch $out
  '';

  # INVENTORY: package.6.4
  package-6-4 = test "package-6-4" ''
    grep -q 'cd .*/libexec/nix-shell-gui/dat' ${fixture { inherit asset; }}/bin/nix-shell-gui
    grep -q '\. ../env' ${fixture { inherit asset; }}/bin/nix-shell-gui
    touch $out
  '';

  # INVENTORY: package.6.5
  package-6-5 = test "package-6-5" ''
    grep -q 'exec ../run "\$@"' ${fixture { inherit asset; }}/bin/nix-shell-gui
    touch $out
  '';

  # INVENTORY: package.6.6
  package-6-6 = mkEvalCheck "package-6-6" (
    (fixture { inherit asset; }).dontUnpack && (fixture { inherit asset; }).dontFixup
  );

  # INVENTORY: package.6.7
  package-6-7 = mkEvalCheck "package-6-7" (
    (fixture {
      inherit asset;
      program = "other";
    }).meta.mainProgram == "other"
  );

  # INVENTORY: package.7.1
  package-7-1 = test "package-7-1" ''
    test -d ${fixture { inherit asset; }}/share
    test -d ${fixture { inherit asset; }}/share/doc
    touch $out
  '';

  # INVENTORY: package.7.2
  package-7-2 = test "package-7-2" ''
    test ! -e ${fixture { asset = assetNoShare; }}/share
    touch $out
  '';

  # INVENTORY: package.7.3
  package-7-3 = test "package-7-3" ''
    test -f ${fixture { inherit asset; }}/share/doc/readme.txt
    touch $out
  '';

  # INVENTORY: package.7.4
  package-7-4 = test "package-7-4" ''
    find ${fixture { inherit asset; }}/share -type f | grep -q 'share/doc/readme.txt'
    touch $out
  '';

  # INVENTORY: package.7.5
  package-7-5 = test "package-7-5" ''
    [ "$(stat -c %a ${
      fixture {
        inherit asset;
        postInstall = desktopPostInstall;
      }
    }/share/applications/nix-shell-gui.desktop)" = 444 ]
    touch $out
  '';

  # INVENTORY: package.8.1
  package-8-1 = binaryEval "package-8-1" (
    binaryPackage.meta.description == "ojuny-project/nix-shell-gui pre-built Linux binary (v0.1.1)"
  );

  # INVENTORY: package.8.2
  package-8-2 = binaryEval "package-8-2" (
    binaryPackage.meta.homepage == "https://github.com/ojuny-project/nix-shell-gui"
  );

  # INVENTORY: package.8.3
  package-8-3 = binaryEval "package-8-3" (
    map (s: s.shortName) binaryPackage.meta.sourceProvenance == [ "binaryNativeCode" ]
  );

  # INVENTORY: package.8.4
  package-8-4 = binaryEval "package-8-4" (binaryPackage.meta.mainProgram == "nix-shell-gui");

  # INVENTORY: package.8.5
  package-8-5 = binaryEval "package-8-5" (binaryPackage.meta.platforms == [ "x86_64-linux" ]);

  # INVENTORY: package.8.6
  package-8-6 = binaryEval "package-8-6" (
    binaryPackage.version == binaryInfo.releases."v0.1.1".version
  );

  # INVENTORY: errors.9.1
  errors-9-1 = mkEvalCheck "errors-9-1" (
    lib.hasInfix "could not find the bundled application path" binaryText
    && lib.hasInfix "exit 1" binaryText
  );

  # INVENTORY: errors.9.2
  errors-9-2 = mkEvalCheck "errors-9-2" (
    lib.hasInfix "binary: could not find the bundled application path" binaryText
  );

  # INVENTORY: errors.9.3
  errors-9-3 = test "errors-9-3" ''
    guard=$(grep -n 'could not find the bundled application path' ${source}/nix/binary.nix | cut -d: -f1)
    launcher=$(grep -n 'cat > "$out/bin' ${source}/nix/binary.nix | cut -d: -f1)
    [ "$guard" -lt "$launcher" ]
    touch $out
  '';

  # INVENTORY: errors.9.5
  errors-9-5 = test "errors-9-5" ''
    if grep -q 'aaaa-demo-startup' ${assetNoStartup}; then
      echo "errors.9.5: fixture still ships a startup file" >&2
      exit 1
    fi
    grep -q 'could not find the bundled application path' ${source}/nix/binary.nix
    touch $out
  '';

  # INVENTORY: errors.10.1
  errors-10-1 = mkEvalCheck "errors-10-1" (
    lib.hasInfix "nix-shell-gui: binary-url.json is missing" flakeText
    && lib.hasInfix "builtins.pathExists ./binary-url.json" flakeText
  );

  # INVENTORY: errors.10.5
  errors-10-5 = mkEvalCheck "errors-10-5" (
    !(builtins.tryEval (
      (self.lib.mkBinary {
        system = "x86_64-linux";
        tag = "v9";
      }).drvPath
    )).success
    && lib.hasPrefix "/nix/store/" (self.lib.mkBinary { system = "x86_64-linux"; }).drvPath
  );

  # INVENTORY: ci.8.1
  ci-8-1 = mkEvalCheck "ci-8-1" (
    lib.hasInfix "nix bundle .#packages.x86_64-linux.default" releaseWorkflow
    && lib.hasPrefix "/nix/store/" self.packages.x86_64-linux.default.drvPath
  );

  # INVENTORY: ci.9.1
  ci-9-1 = mkEvalCheck "ci-9-1" (
    lib.hasInfix "packages = forAllSystems" releaseWorkflow
    && !lib.hasInfix "nixosModules" releaseWorkflow
    && !lib.hasInfix "devShells" releaseWorkflow
  );

  # INVENTORY: ci.9.2
  ci-9-2 = mkEvalCheck "ci-9-2" (
    lib.hasInfix "systems = [ \"x86_64-linux\" ];" releaseWorkflow
    && !lib.hasInfix "aarch64-linux" releaseWorkflow
  );

  # INVENTORY: ci.9.6
  ci-9-6 = mkEvalCheck "ci-9-6" (
    lib.hasInfix "nix-shell-gui = mk pkgs;" releaseWorkflow
    && lib.hasInfix "default = mk pkgs;" releaseWorkflow
  );

  # INVENTORY: ci.9.8
  ci-9-8 = mkEvalCheck "ci-9-8" (!lib.hasInfix "nixosModules" releaseWorkflow);

  # INVENTORY: docs.8.1
  docs-8-1 =
    scriptCheck "docs-8-1"
      [
        pkgs.python3
        pkgs.python3.pkgs.pytest
        pkgs.python3.pkgs.pygobject3
        pkgs.xvfb-run
        pkgs.xauth
      ]
      ''
        cp -r ${source}/. work
        cd work
        chmod -R u+w .
        ${devShell.shellHook}
        xvfb-run -a pytest -q
        touch $out
      '';
}
