package com.guardianx.mobile;
public class ServerAddressTest {
 public static void main(String[] args){int n=0;
 String[][] cases={{"https://example.com/","https://example.com"},{"example.com","https://example.com"},{"http://10.0.2.2:8000","http://10.0.2.2:8000"},{"http://10.evil.test",null},{"https://x.test/path",null},{"https://user:pass@x.test",null},{"https://x.test?key=1",null},{"https://x.test#x",null},{"javascript:alert(1)",null},{"https://x.test:0",null},{"https://x.test:99999",null},{"",null}};
 for(String[] c:cases){if(!java.util.Objects.equals(c[1],ServerAddress.normalize(c[0],true)))throw new AssertionError(c[0]);n++;}
 if(ServerAddress.normalize("http://192.168.1.4:8000",false)!=null)throw new AssertionError("Release HTTP accepted");
 System.out.println((n+1)+" endpoint validation tests passed");
 }
}
