package com.agy.shell;

import android.os.IBinder;
import android.os.Looper;

import java.io.File;

/**
 * Universal {@code /system/bin/app_process} CLI entry point for {@code rish}.
 * Works seamlessly with Sui (Magisk / KernelSU / APatch), official Shizuku,
 * and all third-party Shizuku forks without hardcoding {@code moe.shizuku.privileged.api}
 * or requiring external APK DEX loading.
 */
public final class AgyRishMain {

    private AgyRishMain() {
    }

    public static void main(String[] args) {
        if (Looper.getMainLooper() == null) {
            Looper.prepareMainLooper();
        }
        if (args == null) {
            args = new String[0];
        }

        String pkg = ShizukuBinderClient.resolveCallingPackage(null);
        IBinder binder = ShizukuBinderClient.acquireBinder(null, pkg, 850L);

        if (args.length == 1 && "--agy-status".equals(args[0])) {
            boolean alive = binder != null && binder.pingBinder();
            int uid = alive ? ShizukuBinderClient.getServerUid(binder) : -1;
            int ver = alive ? ShizukuBinderClient.getServerVersion(binder) : -1;
            boolean perm = alive && ShizukuBinderClient.checkSelfPermission(binder);
            System.out.println("package=" + pkg
                    + " alive=" + alive
                    + " sui=" + ShizukuBinderClient.isSui()
                    + " serverUid=" + uid
                    + " serverVersion=" + ver
                    + " permission=" + perm);
            System.exit(alive ? 0 : 1);
            return;
        }

        if (binder == null || !binder.pingBinder()) {
            System.err.println("rish: neither Sui nor any Shizuku service responded for " + pkg
                    + " (start Sui/Shizuku and grant permission to Antigravity).");
            System.err.flush();
            System.exit(1);
            return;
        }

        if (!ShizukuBinderClient.ensurePermission(binder, pkg, 15000L)) {
            System.err.println("rish: permission denied by Sui/Shizuku for " + pkg + ".");
            System.err.flush();
            System.exit(1);
            return;
        }

        String[] argv = new String[args.length + 1];
        argv[0] = "/system/bin/sh";
        System.arraycopy(args, 0, argv, 1, args.length);

        String[] env = ShizukuBinderClient.buildCleanRemoteEnv();
        String cwd = null;
        try {
            cwd = new File("").getAbsolutePath();
        } catch (Throwable ignored) {
        }

        try {
            int code = ShizukuBinderClient.runRemoteProcess(
                    binder, argv, env, cwd, System.in, System.out, System.err);
            System.out.flush();
            System.err.flush();
            System.exit(code);
        } catch (Throwable t) {
            System.err.println("rish: remote execution failed: "
                    + (t.getMessage() != null ? t.getMessage() : t.getClass().getSimpleName()));
            System.err.flush();
            System.exit(1);
        }
    }
}
