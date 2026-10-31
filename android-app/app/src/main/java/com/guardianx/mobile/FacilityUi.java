package com.guardianx.mobile;

/** Presentation vocabulary for server-registered facility types. Never grants access. */
final class FacilityUi {
    private FacilityUi() {}
    static String heading(String type) {
        if (type == null) return "My Facility";
        switch (type) {
            case "school": return "My School";
            case "hospital": return "My Hospital";
            case "office": return "My Office";
            case "coaching": return "My Institute";
            case "home": return "My Home";
            case "commercial": return "My Building";
            default: return "My Facility";
        }
    }
    static String locations(String type) {
        if (type == null) return "Buildings, floors and rooms";
        switch (type) {
            case "school": return "Classrooms, laboratories and staff rooms";
            case "hospital": return "Wards, laboratories and patient-care areas";
            case "office": return "Departments, meeting rooms and server rooms";
            case "coaching": return "Classrooms, reception and staircases";
            case "home": return "Kitchen, bedrooms and living areas";
            case "commercial": return "Shops, common areas and electrical rooms";
            default: return "Buildings, floors and rooms";
        }
    }
    static String readiness(String type) {
        return "home".equals(type) ? "Household emergency readiness" : "Facility emergency readiness";
    }
}
