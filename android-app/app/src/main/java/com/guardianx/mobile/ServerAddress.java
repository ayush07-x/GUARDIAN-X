package com.guardianx.mobile;

import java.net.URI;
import java.util.Locale;

/** A connection origin, never a login URL, credential or arbitrary path. */
final class ServerAddress {
    static String normalize(String input, boolean allowLocalHttp) {
        if (input == null || input.trim().isEmpty()) return null;
        try {
            String value = input.trim();
            if (!value.contains("://")) value = "https://" + value;
            URI u = new URI(value);
            String scheme = u.getScheme().toLowerCase(Locale.ROOT);
            String host = u.getHost();
            if (host == null || host.isEmpty() || u.getUserInfo() != null ||
                u.getRawQuery() != null || u.getRawFragment() != null ||
                u.getPort() == 0 || u.getPort() > 65535 ||
                !(u.getRawPath().isEmpty() || u.getRawPath().equals("/"))) return null;
            boolean local = host.equals("localhost") || host.equals("[::1]") || host.equals("::1") ||
                host.startsWith("127.") || host.startsWith("10.") || host.startsWith("192.168.") ||
                host.matches("172\\.(1[6-9]|2[0-9]|3[01])\\.\\d{1,3}\\.\\d{1,3}");
            // Numeric private-address checks must not accept names like 10.example.org.
            if (!host.equals("localhost") && !host.contains(":")) local = local && host.matches("\\d{1,3}(\\.\\d{1,3}){3}");
            if (!scheme.equals("https") && !(allowLocalHttp && local && scheme.equals("http"))) return null;
            return new URI(scheme, null, host.toLowerCase(Locale.ROOT), u.getPort(), null, null, null).toString();
        } catch (Exception e) { return null; }
    }
}
