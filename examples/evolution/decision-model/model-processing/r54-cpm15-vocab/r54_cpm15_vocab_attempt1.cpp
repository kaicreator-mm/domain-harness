#include "llama.h"
#include <fstream>
#include <iostream>
#include <iterator>
#include <stdexcept>
#include <vector>
#include <string>
int main(int argc,char**argv){
 if(argc<3)return 2;
 llama_backend_init();
 auto p=llama_model_default_params();p.vocab_only=true;p.n_gpu_layers=0;p.use_mmap=true;
 auto *m=llama_model_load_from_file(argv[1],p);if(!m)return 3;
 auto *v=llama_model_get_vocab(m);int n=llama_vocab_n_tokens(v);
 std::cout<<"VOCAB "<<n<<" BOS "<<llama_vocab_bos(v)<<" EOS "<<llama_vocab_eos(v)<<"\nEOG";
 for(int i=0;i<n;i++)if(llama_vocab_is_eog(v,i))std::cout<<" "<<i;std::cout<<"\n";
 for(int i=2;i<argc;i++){
  std::ifstream f(argv[i],std::ios::binary);if(!f)throw std::runtime_error("file");
  std::string s((std::istreambuf_iterator<char>(f)),{});
  std::vector<llama_token> t(s.size()+16);auto c=llama_tokenize(v,s.data(),s.size(),t.data(),t.size(),false,true);
  if(c<=0)throw std::runtime_error("tokenize");std::cout<<"TOK "<<i-2;for(int j=0;j<c;j++)std::cout<<" "<<t[j];std::cout<<"\n";
 }
 llama_model_free(m);llama_backend_free();return 0;
}
