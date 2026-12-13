package com.agy.net;

import android.util.Log;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Resolves the small, fixed set of Google API hostnames the core always
 * needs (the cloud-code/model endpoints and the OAuth token/userinfo
 * endpoints) through Android's own resolver, so they can be pinned into the
 * sandboxed core's hosts file.
 *
 * The core's Go runtime does its own DNS resolution directly against
 * whatever nameservers are in the sandbox's resolv.conf (plain UDP/TCP port
 * 53), bypassing Android's system resolver entirely. Some networks block
 * exactly that path for external IPs while leaving Android's own (usually
 * encrypted, proxied) resolution untouched, so every app on the device gets
 * a working internet connection except this one. Resolving these few fixed
 * hostnames here, through the path that already works, and writing them as
 * static hosts entries lets the core skip its own (broken, on such a
 * network) DNS lookup for them entirely -- Go's pure resolver (the core
 * runs with GODEBUG=netdns=go) checks the hosts file before querying any
 * nameserver.
 */
public final class HostsResolver {

    private static final String TAG = "HostsResolver";

    private static final String[] REQUIRED_HOSTS = {
            "generativelanguage.googleapis.com",
            "daily-cloudcode-pa.googleapis.com",
            "oauth2.googleapis.com",
            "www.googleapis.com",
            "accounts.google.com",
    };

    private HostsResolver() {
    }

    /**
     * Resolves {@link #REQUIRED_HOSTS} via Android's resolver. Each lookup is
     * independent; one failing (or the network being down entirely) does not
     * block or drop the others. Returns host -> first resolved IP literal,
     * only for hosts that actually resolved.
     */
    public static Map<String, String> resolveRequiredHosts() {
        Map<String, String> result = new LinkedHashMap<>();
        for (String host : REQUIRED_HOSTS) {
            try {
                InetAddress addr = InetAddress.getByName(host);
                String ip = addr.getHostAddress();
                if (ip != null && !ip.isEmpty()) {
                    result.put(host, ip);
                }
            } catch (UnknownHostException e) {
                Log.w(TAG, "cannot resolve " + host + " via Android resolver", e);
            } catch (Exception e) {
                Log.w(TAG, "unexpected error resolving " + host, e);
            }
        }
        return result;
    }
}
