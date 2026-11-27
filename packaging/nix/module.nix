# NixOS module:  imports = [ linuxblaster-control.nixosModules.default ];
#                programs.linuxblaster-control.enable = true;
{ config, lib, pkgs, ... }:

let
  cfg = config.programs.linuxblaster-control;
in
{
  options.programs.linuxblaster-control = {
    enable = lib.mkEnableOption "Linuxblaster Control for the Sound BlasterX G6";
    package = lib.mkOption {
      type = lib.types.package;
      # Built from the nixpkgs of your system, not from the one this flake locks.
      default = pkgs.callPackage ./package.nix { };
      defaultText = lib.literalExpression "pkgs.callPackage ./package.nix { }";
      description = "The linuxblaster-control package to install.";
    };
    loadAudioDriverEarly = lib.mkOption {
      type = lib.types.bool;
      default = false;
      description = ''
        Load snd-usb-audio from the initrd. Fixes "no sound after boot until
        replugging": the G6 falls back to USB 1.1 when no audio driver talks
        to it within about 3.5 s (see the README).
      '';
    };
  };

  config = lib.mkIf cfg.enable {
    environment.systemPackages = [ cfg.package ];
    services.udev.packages = [ cfg.package ];
    boot.initrd.kernelModules = lib.mkIf cfg.loadAudioDriverEarly [ "snd_usb_audio" ];
  };
}
