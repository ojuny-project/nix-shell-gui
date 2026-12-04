{
  description = "GTK app store for temporarily launching nixpkgs packages via nix run / nix shell";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs =
    {
      self,
      nixpkgs,
      flake-utils,
    }:
    let
      binaryInfo =
        if builtins.pathExists ./binary-url.json then
          builtins.fromJSON (builtins.readFile ./binary-url.json)
        else
          null;

      desktopPostInstall = ''
        install -Dm644 ${./nix-shell-gui.desktop} "$out/share/applications/nix-shell-gui.desktop"
      '';

      mkBinary =
        {
          system,
          tag ? (
            if binaryInfo == null then throw "nix-shell-gui: binary-url.json is missing" else binaryInfo.latest
          ),
          package ? "nix-shell-gui",
        }:
        let
          release =
            if binaryInfo == null then
              throw "nix-shell-gui: binary-url.json is missing"
            else
              binaryInfo.releases.${tag}
                or (throw "nix-shell-gui: release '${tag}' is not recorded in binary-url.json");
          packageInfo =
            release.packages.${package}
              or (throw "nix-shell-gui: package '${package}' is not recorded in release '${tag}'");
          pkgs = import nixpkgs { inherit system; };
        in
        pkgs.callPackage ./nix/binary.nix {
          name = package;
          program = packageInfo.program or package;
          inherit (packageInfo) file;
          info = {
            inherit (binaryInfo) repo system;
            inherit (release) tag version;
            inherit (packageInfo) url hash;
          };
          postInstall = desktopPostInstall;
        };

      nixosModule =
        {
          config,
          lib,
          pkgs,
          ...
        }:
        {
          options.services.nix-shell-gui = {
            enable = lib.mkEnableOption "nix-shell-gui, a GTK app store for temporarily launching nixpkgs packages";

            package = lib.mkOption {
              type = lib.types.package;
              default = self.packages.${pkgs.stdenv.hostPlatform.system}.default;
              description = "Package that provides the nix-shell-gui executable.";
            };
          };

          config = lib.mkIf config.services.nix-shell-gui.enable {
            environment.systemPackages = [ config.services.nix-shell-gui.package ];
          };
        };
    in
    flake-utils.lib.eachSystem [ "x86_64-linux" "aarch64-linux" ] (
      system:
      let
        pkgs = nixpkgs.legacyPackages.${system};
        python = pkgs.python3;

        gtkTypelibPath = pkgs.lib.makeSearchPath "lib/girepository-1.0" [
          pkgs.glib
          pkgs.gobject-introspection
          pkgs.gtk3
          pkgs.pango.out
          pkgs.gdk-pixbuf
          pkgs.harfbuzz
          pkgs.at-spi2-core
        ];
        gtkLibraryPath = pkgs.lib.makeLibraryPath [
          pkgs.glib
          pkgs.gtk3
          pkgs.pango
          pkgs.cairo
          pkgs.gdk-pixbuf
          pkgs.atk
          pkgs.harfbuzz
        ];
        gsettingsSchemaDir = "${pkgs.gsettings-desktop-schemas}/share/gsettings-schemas/${pkgs.gsettings-desktop-schemas.name}";

        nix-shell-gui = python.pkgs.buildPythonApplication {
          pname = "nix-shell-gui";
          version = "0.1.0";
          src = ./.;
          pyproject = true;

          nativeBuildInputs = [
            pkgs.wrapGAppsHook3
            python.pkgs.setuptools
            python.pkgs.wheel
          ];

          buildInputs = [
            pkgs.glib
            pkgs.gtk3
            pkgs.pango
            pkgs.cairo
            pkgs.gdk-pixbuf
            pkgs.atk
            pkgs.at-spi2-atk
            pkgs.at-spi2-core
            pkgs.harfbuzz
            pkgs.gobject-introspection
            pkgs.gsettings-desktop-schemas
          ];

          propagatedBuildInputs = [
            python.pkgs.pygobject3
          ];

          postInstall = ''
            install -Dm644 ${./nix-shell-gui.desktop} \
              "$out/share/applications/nix-shell-gui.desktop"
          '';

          preFixupPhases = [ "collectGiPaths" ];

          collectGiPaths = ''
            gappsWrapperArgs+=(--prefix GI_TYPELIB_PATH : "${
              pkgs.lib.makeSearchPath "lib/girepository-1.0" [
                pkgs.glib
                pkgs.gobject-introspection
                pkgs.gtk3
                pkgs.pango.out
                pkgs.gdk-pixbuf
                pkgs.harfbuzz
                pkgs.at-spi2-core
              ]
            }")
            gappsWrapperArgs+=(--prefix LD_LIBRARY_PATH : "${
              pkgs.lib.makeLibraryPath [
                pkgs.glib
                pkgs.gtk3
                pkgs.pango
                pkgs.cairo
                pkgs.gdk-pixbuf
                pkgs.atk
                pkgs.harfbuzz
              ]
            }")
          '';
        };
      in
      {
        packages = {
          default = nix-shell-gui;
        }
        // (
          if binaryInfo != null && binaryInfo.system == system then
            {
              nix-shell-gui-binary = mkBinary { inherit system; };
            }
          else
            { }
        );
        apps.default = {
          type = "app";
          program = "${nix-shell-gui}/bin/nix-shell-gui";
        };

        apps.ci = {
          type = "app";
          program = "${
            pkgs.writeShellApplication {
              name = "ci";
              runtimeInputs = [ pkgs.nix ];
              text = ''
                exec nix flake check "$@"
              '';
            }
          }/bin/ci";
        };

        devShells.default = pkgs.mkShell {
          packages = [
            pkgs.nix
            nix-shell-gui
            python
            python.pkgs.pygobject3
            python.pkgs.pytest
            pkgs.pyright
            pkgs.ruff
            pkgs.xvfb-run
            pkgs.xauth
          ];
          shellHook = ''
            export PYTHONPATH="${nix-shell-gui}/${python.sitePackages}:${python.pkgs.pygobject3}/${python.sitePackages}"
            export GI_TYPELIB_PATH="${gtkTypelibPath}"
            export LD_LIBRARY_PATH="${gtkLibraryPath}"
            export GSETTINGS_SCHEMA_DIR="${gsettingsSchemaDir}"
            export GSETTINGS_BACKEND=memory
          '';
        };

        checks = {
          default =
            pkgs.runCommand "nix-shell-gui-tests"
              {
                nativeBuildInputs = [
                  python
                  python.pkgs.pytest
                  pkgs.xvfb-run
                  pkgs.xauth
                ];
              }
              ''
                export PYTHONPATH="${nix-shell-gui}/${python.sitePackages}:${python.pkgs.pygobject3}/${python.sitePackages}"
                export GI_TYPELIB_PATH="${gtkTypelibPath}"
                export LD_LIBRARY_PATH="${gtkLibraryPath}"
                export GSETTINGS_SCHEMA_DIR="${gsettingsSchemaDir}"
                export GSETTINGS_BACKEND=memory
                cp -r ${./.}/. .
                chmod -R u+w .
                xvfb-run -a pytest -q
                mkdir -p $out
              '';

          hydra-jobs =
            assert builtins.attrNames self.hydraJobs == [ "x86_64-linux" ];
            assert self.hydraJobs.x86_64-linux ? full;
            pkgs.runCommand "check-hydra-jobs" { } ''
              touch $out
            '';
        }
        // import ./tests/light-nix/checks.nix {
          inherit pkgs binaryInfo;
          lib = pkgs.lib;
          inherit self;
          source = ./.;
        }
        // import ./tests/heavy-nix/checks.nix {
          inherit self pkgs;
        };
      }
    )
    // {
      hydraJobs = {
        x86_64-linux =
          let
            pkgs = nixpkgs.legacyPackages.x86_64-linux;
            lib = pkgs.lib;
            packageOutputs = lib.filterAttrs (_: lib.isDerivation) self.packages.x86_64-linux;
            nixosOutputs = lib.mapAttrs (_: config: config.config.system.build.toplevel) (
              lib.filterAttrs (
                _: config:
                let
                  toplevel = config.config.system.build.toplevel or null;
                in
                toplevel != null && toplevel.system == "x86_64-linux"
              ) (self.nixosConfigurations or { })
            );
            outputs = lib.mapAttrsToList (name: path: { inherit name path; }) (packageOutputs // nixosOutputs);
          in
          packageOutputs
          // lib.mapAttrs' (name: path: lib.nameValuePair "system-${name}" path) nixosOutputs
          // {
            full =
              (pkgs.linkFarm "nix-shell-gui-full" outputs)
              // {
                paths = builtins.map (output: output.path) outputs;
              };
            checks = self.checks.x86_64-linux;
          };
      };
      lib.mkBinary = mkBinary;
      nixosModules.default = nixosModule;
    };
}
